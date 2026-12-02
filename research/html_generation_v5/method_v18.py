"""Explicit content-frame synthesis, lowered to the existing Mobile hierarchy.

The source-owned host frame remains fixed by the shallow plan. The model's
top-level layout/style belong to an ordinary content container inside that
frame. This is a new generation contract, never a repair of old failed output.
"""
from copy import deepcopy
import hashlib
import json
from viewport_v3.contracts import schema_errors
from viewport_v3.errors import parse_json
from .method_v17 import build as previous_build, enable_typography
from .method_v9 import decode as previous_decode, normalize
from .method_v6 import concise_errors


FRAME_GUIDE = '''
EXPLICIT CONTENT FRAME:
The host supplies an invisible, fixed source-ownership frame. You supply its ONE content container using top-level layout, style and nodes. layout is row or column, chosen from the actual content flow. Top-level style belongs to this content container, NOT the host: set its width explicitly and use its margins for the observed outer inset; its padding is the space INSIDE the content surface. width/height/margins are legal here. A visible strip can be49px tall inside a50px ownership frame; preserve that distinction. Do not force the visible surface to fill unused ownership whitespace. For a filled surface, explicitly set its observed height; height may be omitted for genuinely natural-flow content.
The content container starts at the host's top-left plus its own margins. Account for each source inset once. nodes stays a FLAT hierarchical list. parent="root" means this content container; parent="some_id" means that declared container. The host itself is not a node you output. Do not add a redundant full-frame wrapper just to change direction: choose top-level layout directly. Add nested rows/columns for actual sections, cards and column intervals. Child widths + gaps + margins must fit their parent's usable width after padding/borders. Preserve full-width headings and paragraphs above/below partial-height columns.
Every node still requires id, parent, kind, role and style (use {} when a style has no properties). Container direction is expressed only by layout/kind, never style.flexDirection. All existing typed vocabulary, nonnegative spacing, typography and semantic-content rules remain enforced.
'''


def canonical_body(body):
    result = deepcopy(body)
    schema = result['text']['format']['schema']
    schema['properties'].pop('layout')
    schema['required'].remove('layout')
    schema['properties']['style'] = schema['$defs'].pop('host_root_style')
    schema['properties']['nodes']['maxItems'] = 249
    return result


def lower(value):
    """Preserve all model content; insert only the explicit frame relationship."""
    ids = {n['id'] for n in value['nodes']}
    content_id = 'content_frame'
    while content_id in ids:
        content_id += '_'
    children = deepcopy(value['nodes'])
    for node in children:
        if node['parent'] == 'root':
            node['parent'] = content_id
    content = dict(id=content_id, parent='root', kind=value['layout'],
                   role='source content frame', style=deepcopy(value['style']))
    return dict(style=dict(alignItems='flex-start', justifyContent='flex-start'),
                nodes=[content, *children]), content_id


def build(model, case, group, arm, repair=None, preview=None):
    body, bindings, shallow = previous_build(model, case, group, arm, repair, preview)
    if arm != 'dsl':
        return body, bindings, shallow
    schema = body['text']['format']['schema']
    schema['$defs']['host_root_style'] = deepcopy(schema['properties']['style'])
    row = next(v for v in schema['$defs']['node']['anyOf']
               if v['properties']['kind']['enum'] == ['row'])
    style = deepcopy(row['properties']['style'])
    if '$ref' in style:
        style = deepcopy(schema['$defs'][style['$ref'].split('/')[-1]])
    style['required'] = list(dict.fromkeys([*style.get('required', []), 'width']))
    schema['properties']['style'] = style
    schema['properties']['layout'] = dict(type='string', enum=['row', 'column'])
    schema['required'].append('layout')
    schema['properties']['nodes']['maxItems'] = 248
    first = body['input'][0]['content'][0]
    head, shared = first['text'].split('SHARED_SOURCE_EVIDENCE=', 1)
    old = "OUTPUT: exactly one object with style and nodes; no groups wrapper and no group ID field. The host binds this response to the requested group. style is the implicit root's inside-frame style, with no root width/height/margins. Its row/column layout is given by the shared shallow plan."
    assert old in head
    head = head.replace(old, 'OUTPUT: exactly one object with layout, style and nodes; no groups wrapper and no group ID field. The host binds this response to the requested group. layout and style describe the explicit content frame defined below.')
    old = 'Root style never has width, height or margins: use root padding for the source inset, or a sized nested container with nonnegative margins.'
    assert old in head
    head = head.replace(old, 'Content-frame style allows width, height and nonnegative margins. Its width is required; the external host frame remains fixed.')
    start = head.index('The shallow root direction is an outer-frame convention')
    end = head.index('Before returning, check', start)
    head = head[:start] + head[end:]
    start = head.index('CONTENT TREE ALLOCATION:')
    end = head.index('TEXT LINE BOXES:', start)
    head = head[:start] + head[end:]
    first['text'] = head + FRAME_GUIDE + '\nSHARED_SOURCE_EVIDENCE=' + shared
    return body, bindings, shallow


def decode(text, body, case, group, shallow, arm):
    if arm != 'dsl':
        return previous_decode(text, body, case, group, shallow, arm)
    value, errors = parse_json(text, 'content_frame_v18')
    changes = []
    if not errors:
        value, changes = normalize(value, arm)
        errors = schema_errors(value, body['text']['format']['schema'], 'content_frame_v18')
    if errors:
        return None, dict(valid=False, issues=concise_errors(errors, body['text']['format']['schema']))
    payload, content_id = lower(value)
    canonical, report = previous_decode(json.dumps(payload, ensure_ascii=False), canonical_body(body), case, group, shallow, arm)
    report.update(content_frame_id=content_id, original_response_sha256=hashlib.sha256(text.encode()).hexdigest(),
                  transport_normalization=changes,
                  semantic_styles_text_actions_preserved=True,
                  frame_policy='Model top-level style/layout becomes one ordinary typed content container. Its root-parent links are rebound beneath a fixed, unpainted source-owned host. No dimensions, fonts, text, actions or child order are changed. Canonical validation and HTML compilation remain mandatory.')
    return canonical, report
