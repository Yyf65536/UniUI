"""One paired retest with compact source tracks instead of the full rectangle table."""
import argparse
import fcntl
import json
from pathlib import Path

from PIL import Image

from paper_compact_tracks_v1 import compact
from paper_pipeline_v1.clients import OfficialClient, ScopedClient, verify_release
from viewport_v4.common import ROOT, read, save, sha
from viewport_v8.probe import system_proxy

from .feedback import HtmlEmitter
from .source_prompt_pilot import INPUT, one, GUIDANCE
from .source_prompt_controls import MODEL, PAGE


class CompactClient:
    def __init__(self, client, evidence):
        self.client, self.evidence = client, evidence

    def call(self, tag, body, images):
        block = body['input'][0]['content'][-1]
        assert block['text'].startswith(GUIDANCE)
        block['text'] = (GUIDANCE + json.dumps(self.evidence) +
                         '\nTrack rows are ordered absolute source y coordinates. '
                         'Use the measured header/body bands for the existing semantic items, '
                         'the outer row intervals for card sizing and gaps, and do not copy this table into the response.')
        return self.client.call(tag, body, images)


def run(previous, output, node):
    protocol = read(previous/'PROTOCOL.json')
    verify_release(protocol['release_manifest'], protocol['release_sha256'])
    assert all(sha(path)==digest for path,digest in protocol['input_bindings'].items())
    sources = read(INPUT/'SOURCES.json')
    entry = sources[PAGE]['entry']
    with Image.open(entry['receipt']['reference']) as image:
        evidence = compact(image, read(protocol['cells'][PAGE]['evidence']))
    if not any('repeated_track' in row for row in evidence.values()):
        raise ValueError('NO_REPEATED_TRACK_FOUND')
    output.mkdir(exist_ok=False)
    evidence_path = output/'COMPACT_EVIDENCE.json'
    save(evidence_path,evidence)
    protocol.update(pages=[PAGE],models=[MODEL],physical_cap_per_model=4,total_physical_cap=4,
                    scope='One compact evidence retest on the same local stage and fixed group.')
    for path in (previous/'PROTOCOL.json',Path(__file__).resolve(),evidence_path,
                 ROOT/'research/paper_compact_tracks_v1.py'):
        protocol['input_bindings'][str(path)]=sha(path)
    manifest=output/'PROTOCOL.json'
    save(manifest,protocol)
    root=output/MODEL;root.mkdir()
    with (root/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        client=ScopedClient(OfficialClient(root,MODEL,4,system_proxy()),lock,manifest,
                            sha(manifest),protocol,MODEL,'full')
        try:
            result=one(CompactClient(client,evidence),protocol,sources,MODEL,PAGE,root/f'page-{PAGE}',HtmlEmitter(node))
            print(result['status'],flush=True)
        finally:
            client.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('node')
    args=parser.parse_args()
    run(args.previous.resolve(),args.output.resolve(),args.node)


if __name__=='__main__':
    main()
