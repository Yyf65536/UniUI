"""Generate inline typography within semantic paragraphs on the V11 hierarchy."""
from copy import deepcopy
import json
from viewport_v3.errors import parse_json
from viewport_v3.contracts import schema_errors
from .method_v11 import build as previous_build, enable_typography as previous_enable
from .method_v9 import decode as previous_decode, normalize
from .method_v6 import concise_errors
from .rich_text_v19 import run_schema, inspect_runs, plain, nodes

GUIDE = '''
INLINE TEXT RUNS:
A paragraph stays ONE text node even when words have different colors, weights, italics or fonts. For mixed typography, keep text as the complete literal paragraph and add optional runs: an ordered list of {"text":"literal segment","style":{...}}. Concatenating all run texts MUST exactly equal text, including spaces and newlines. Every run has style ({} inherits the paragraph style). Use only the run style properties declared in the schema. A run has no width, height, margins, parent, kind or independent layout. All runs wrap together within their text node's usable width. HTML maps these to nested spans; RN maps to nested Text.
Do not split a sentence into separate flex children merely because a link, inline code phrase or emphasized word changes style. Do not put a continuation in a separate narrow column. Use rows/columns for actual layout blocks, and runs for typography inside one paragraph. Use uniform text without runs when it has no style changes. Infer the paragraph width from the surrounding content track, not the width of one highlighted phrase. Preserve observed paragraph breaks and source-supported line breaks, including their spaces in both text and runs. Run font size must fit the paragraph lineHeight.
'''


def enable_typography():
    previous_enable()
    from .rich_text_v19 import enable
    enable()


def build(model, case, group, arm, repair=None, preview=None):
    previous_enable()
    body, bindings, shallow = previous_build(model, case, group, arm, repair, preview)
    if arm == 'dsl':
        schema = body['text']['format']['schema']
        text = next(v for v in schema['$defs']['node']['anyOf']
                    if v['properties']['kind']['enum'] == ['text'])
        text['properties']['runs'] = run_schema()
        first = body['input'][0]['content'][0]
        head, shared = first['text'].split('SHARED_SOURCE_EVIDENCE=', 1)
        first['text'] = head+GUIDE+'\nSHARED_SOURCE_EVIDENCE='+shared
    return body, bindings, shallow


def decode(text, body, case, group, shallow, arm):
    if arm != 'dsl': return previous_decode(text, body, case, group, shallow, arm)
    value, errors = parse_json(text, 'inline_runs_v19')
    if not errors:
        value, changes = normalize(value, arm)
        errors = schema_errors(value, body['text']['format']['schema'], 'inline_runs_v19') + inspect_runs(value)
    if errors: return None, dict(valid=False, issues=concise_errors(errors, body['text']['format']['schema']))
    # Existing ownership/tree/source constraints are checked on the unchanged
    # complete paragraph text. Typed run styles are independently mandatory.
    canonical, report = previous_decode(json.dumps(plain(value), ensure_ascii=False), body, case, group, shallow, arm)
    if canonical is None: return None, report
    by_id = {group['id']+'__'+n['id']: n['runs'] for n in value['nodes'] if 'runs' in n}
    restored = set()
    for node in nodes(canonical):
        if node['id'] in by_id:
            node['runs'] = deepcopy(by_id[node['id']]); restored.add(node['id'])
    assert restored == set(by_id), 'INLINE_RUN_PARENT_ID_MAPPING'
    from .compiler_html_v19 import compile_html
    pre = deepcopy(case['entry']['preflight']); pre['groups'] = [group]
    pre['topology'] = dict(flow=dict(kind='group', id=group['id'], box=group['box'], core_box=group['core_box']), layers=[])
    try: compile_html(shallow, canonical, pre)
    except (ValueError, AssertionError, KeyError) as exc:
        return None, dict(valid=False, issues=[dict(stage='rich_html_compile', message=str(exc))])
    report.update(inline_text_contract='typed-inline-text-runs-v19', inline_paragraphs=len(by_id),
                  exact_text_conservation=True, run_styles_preserved=True)
    return canonical, report
