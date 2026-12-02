"""Two additional within-stage prompt controls for the fixed page-360 probe."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
from pathlib import Path

from paper_pipeline_v1.clients import OfficialClient, ScopedClient, verify_release
from viewport_v4.common import read, save, sha
from viewport_v8.probe import system_proxy

from .feedback import HtmlEmitter
from .source_prompt_pilot import INPUT, one, GUIDANCE

PAGE, MODEL = '360', 'gpt-5.6-luna'
ARMS = ('original_prompt', 'guidance_without_rectangles')


class Control:
    def __init__(self, client, arm):
        self.client, self.arm = client, arm

    def call(self, tag, body, images):
        blocks = body['input'][0]['content']
        added = blocks.pop()
        assert added['text'].startswith(GUIDANCE)
        if self.arm == 'guidance_without_rectangles':
            guide = GUIDANCE.split('\nSOURCE_RECTANGULAR_SURFACES=')[0]
            guide = guide.replace(' and solid-region evidence below', '')
            blocks.append({'type': 'input_text', 'text': guide})
        return self.client.call(tag, body, images)


def run(previous, output, node):
    protocol = read(previous/'PROTOCOL.json')
    verify_release(protocol['release_manifest'], protocol['release_sha256'])
    assert all(sha(path)==digest for path,digest in protocol['input_bindings'].items())
    protocol.update(pages=[PAGE], models=[MODEL], arms=ARMS, physical_cap_per_arm=4,
                    total_physical_cap=8, scope='Two further controls for identical group, images and local stage.')
    for path in (previous/'PROTOCOL.json', Path(__file__).resolve()):
        protocol['input_bindings'][str(path)] = sha(path)
    output.mkdir(exist_ok=False)
    manifest = output/'PROTOCOL.json'
    save(manifest, protocol)
    digest = sha(manifest)
    proxy = system_proxy()

    def run_arm(arm):
        root = output/arm
        root.mkdir()
        with (root/'process.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            client = ScopedClient(OfficialClient(root, MODEL, 4, proxy), lock,
                                  manifest, digest, protocol, MODEL, 'full')
            try:
                result = one(Control(client, arm), protocol, read(INPUT/'SOURCES.json'), MODEL,
                             PAGE, root/f'page-{PAGE}', HtmlEmitter(node))
                print(arm, result['status'], flush=True)
            finally:
                client.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run_arm, ARMS))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('node')
    args = parser.parse_args()
    run(args.previous.resolve(), args.output.resolve(), args.node)


if __name__ == '__main__':
    main()
