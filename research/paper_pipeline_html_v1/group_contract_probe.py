"""Fresh paired generation on the fixed schema-failure page with an explicit group ledger."""
import argparse
from copy import deepcopy
from pathlib import Path

from viewport_v4.common import read, save, sha
from . import matched_deepseek_32k as matched
from .overall_ten import PromptClient


class GroupContractClient(PromptClient):
    def call(self, tag, body, images):
        body = deepcopy(body)
        schema = body['text']['format']['schema']
        required = schema['properties']['groups']['required']
        message = ('Response completeness check. The top-level JSON object has exactly one key, groups. '
                   'Inside groups return every required group, each exactly once: ' + ', '.join(required) + '. '
                   'All group entries are siblings inside groups. Keep the groups object open until every entry '
                   'is complete. Check the full required list before returning. A partial group list is invalid.')
        body['input'][0]['content'].append(dict(type='input_text', text=message))
        return super().call(tag, body, images)


def run(previous, output, node):
    protocol = read(previous/'PROTOCOL.json')
    assert all(sha(f) == h for f, h in protocol['input_bindings'].items())
    protocol['pages'] = ['69']
    protocol['probe_replay'] = {}
    protocol['input_bindings'].update({str(f): sha(f) for f in (Path(__file__).resolve(), previous/'PROTOCOL.json')})
    protocol['scope'] = 'Paired fresh generation on previously failed page 69. Same explicit completeness instruction on both arms. Diagnostic development probe.'
    output.mkdir(exist_ok=False)
    save(output/'PROTOCOL.json', protocol)
    matched.PromptClient = GroupContractClient
    matched.run(output, node)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('node')
    args = parser.parse_args()
    run(args.previous.resolve(), args.output.resolve(), args.node)
