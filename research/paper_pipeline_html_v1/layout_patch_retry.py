"""One versioned retest of the layout patch's per-node field contract."""
import argparse
from copy import deepcopy
import fcntl
from pathlib import Path

from paper_layout_patch_v1 import ROOT_FRAME, nodes
from paper_pipeline_v1.clients import LegacyClient, ScopedClient
from viewport_v4.common import ROOT, read, save, sha

from .layout_patch_pilot import INPUT, study_case
from .feedback import HtmlEmitter

MODEL = 'glm-5.3-flash'
PAGE = '6'
TEXT_FRAME = {'width', 'height', 'minHeight', 'minWidth', 'maxWidth'}


def restrict_patch_schema(body, selected_roots):
    body = deepcopy(body)
    edit_array = body['text']['format']['schema']['properties']['edits']
    template = edit_array['items']
    root_ids = {node['id'] for node in selected_roots}
    variants = {}
    for root in selected_roots:
        for node in nodes(root):
            forbidden = ROOT_FRAME if node['id'] in root_ids else TEXT_FRAME if node['kind'] == 'text' else set()
            variants.setdefault(tuple(sorted(forbidden)), []).append(node['id'])
    shapes = []
    for keys, ids in variants.items():
        shape = deepcopy(template)
        props = shape['properties']
        props['id']['enum'] = ids
        props['set']['properties'] = {k: v for k, v in props['set']['properties'].items() if k not in keys}
        props['remove']['items']['enum'] = [k for k in props['remove']['items']['enum'] if k not in keys]
        shapes.append(shape)
    edit_array['items'] = {'anyOf': shapes}
    body['input'][0]['content'].append({
        'type': 'input_text',
        'text': 'The schema assigns IDs to field-allowance classes. Root group frames are immutable. '
                'To widen text tracks, edit the owning container; no text width/minWidth/maxWidth or height/minHeight.',
    })
    return body


class RestrictedClient:
    def __init__(self, client, roots):
        self.client, self.roots = client, roots

    def call(self, stage, body, images):
        return self.client.call(stage, restrict_patch_schema(body, self.roots), images)


def run(previous, output, node):
    old_protocol = previous/'PROTOCOL.json'
    protocol = read(old_protocol)
    invalid = previous/MODEL/f'page-{PAGE}'/'RESULT.json'
    assert read(invalid)['error'] == 'PATCH_FIXED_TEXT_SIZE'
    for path, digest in protocol['input_bindings'].items():
        assert sha(path) == digest
    bindings = protocol['input_bindings']
    for path in (old_protocol, invalid, Path(__file__).resolve()):
        bindings[str(path)] = sha(path)
    protocol.update(pages=[PAGE], models=[MODEL], logical_requests=1, total_physical_cap=3,
                    physical_cap_per_model=3, original_protocol=str(old_protocol),
                    revision='Per-ID style constraints are expressed in the request schema, preserving patch acceptance.')
    output.mkdir(exist_ok=False)
    manifest = output/'PROTOCOL.json'
    save(manifest, protocol)
    dest = output/MODEL
    dest.mkdir()
    with (dest/'process.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raw = LegacyClient(dest, MODEL, 3)
        client = ScopedClient(raw, lock, manifest, sha(manifest), protocol, MODEL, 'full')
        try:
            baseline = Path(protocol['cases'][MODEL][PAGE]['source'])
            roots = [item['root'] for item in read(baseline/'local.json')['locals']
                     if item['group_id'] in protocol['targets'][PAGE]]
            result = study_case(RestrictedClient(client, roots), protocol, read(INPUT/'SOURCES.json'),
                                MODEL, PAGE, dest/f'page-{PAGE}', HtmlEmitter(node))
            print(MODEL, PAGE, result['status'], flush=True)
        finally:
            client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('node')
    args = parser.parse_args()
    run(args.previous.resolve(), args.output.resolve(), args.node)


if __name__ == '__main__':
    main()
