"""Backend-neutral proposal for bounded layout edits to an accepted UniUI DSL."""
import base64
from copy import deepcopy
import json
import math

from paper_pipeline_v1.policy import MAX_OUTPUT_TOKENS, check_body
from viewport_v4.common import sha

PIXELS = ('width', 'minWidth', 'maxWidth', 'height', 'minHeight', 'gap', 'padding',
          'paddingTop', 'paddingBottom', 'paddingLeft', 'paddingRight',
          'marginTop', 'marginBottom', 'marginLeft', 'marginRight', 'flex')
ALIGN = {
    'alignItems': ['flex-start', 'center', 'flex-end', 'stretch'],
    'alignSelf': ['flex-start', 'center', 'flex-end', 'stretch'],
    'justifyContent': ['flex-start', 'center', 'flex-end', 'space-between', 'space-around'],
    'flexWrap': ['wrap', 'nowrap'],
}
ROOT_FRAME = {'width', 'minWidth', 'maxWidth', 'height', 'minHeight', 'marginTop',
              'marginBottom', 'marginLeft', 'marginRight', 'flex', 'alignSelf'}


def nodes(root):
    yield root
    for child in root.get('children', []):
        yield from nodes(child)


def request(model, groups, images):
    properties = {key: {'type': 'number', 'minimum': 0} for key in PIXELS}
    for key in ('width', 'minWidth', 'maxWidth'):
        properties[key] = {'anyOf': [properties[key], {'type': 'string', 'pattern': r'^\d+(\.\d+)?%$'}]}
    properties.update({key: {'enum': values} for key, values in ALIGN.items()})
    ids = [n['id'] for group in groups for n in nodes(group['accepted_root'])]
    schema = {
        'type': 'object', 'required': ['edits'], 'additionalProperties': False,
        'properties': {'edits': {'type': 'array', 'maxItems': 24, 'items': {
            'type': 'object', 'required': ['id', 'set', 'remove'], 'additionalProperties': False,
            'properties': {'id': {'enum': ids}, 'set': {
                'type': 'object', 'properties': properties, 'additionalProperties': False},
                'remove': {'type': 'array', 'items': {'enum': list(properties)}, 'uniqueItems': True}},
        }}},
    }
    instruction = (
        'Propose one bounded layout patch for an accepted hierarchical UniUI DSL. '
        'Use the source region, the matching rendered region and actual element/text boxes. '
        'Coordinates in the evidence are viewport pixels. The crop begins at its group box origin. '
        'Keep all existing nodes, hierarchy, actions, text, typography, colors and group frames. '
        'Use normal nested flex layout. Adjust only widths, tracks, spacing or alignment. '
        'Do not set height or width on text. Never crop, hide, shrink fonts, or add content. '
        'Use the source OCR and images to avoid moving accurate siblings when fixing another track. '
        'Only edit the requested groups. Each ID appears at most once. Use an empty edits array when unsure.\n'
    )
    content = [{'type': 'input_text', 'text': instruction + json.dumps(groups, ensure_ascii=False)}]
    bindings = []
    for label, path in images:
        bindings.append(dict(label=label, path=str(path), sha256=sha(path)))
        content.extend([{'type': 'input_text', 'text': label},
                        {'type': 'input_image', 'detail': 'high',
                         'image_url': 'data:image/png;base64,' + base64.b64encode(path.read_bytes()).decode()}])
    body = dict(model=model, input=[dict(role='user', content=content)], reasoning={'effort': 'low'},
                max_output_tokens=MAX_OUTPUT_TOKENS, store=False,
                text={'format': {'type': 'json_schema', 'name': 'uniui_layout_patch', 'strict': True,
                                 'schema': schema}})
    check_body(body)
    return body, bindings


def apply(local, group_ids, proposal):
    if not isinstance(proposal, dict) or set(proposal) != {'edits'} or not isinstance(proposal['edits'], list):
        raise ValueError('PATCH_ENVELOPE')
    if len(proposal['edits']) > 24:
        raise ValueError('PATCH_EDIT_LIMIT')
    revised = deepcopy(local)
    roots = [item['root'] for item in revised['locals'] if item['group_id'] in group_ids]
    by_id = {node['id']: node for root in roots for node in nodes(root)}
    root_ids = {root['id'] for root in roots}
    seen = set()
    for edit in proposal['edits']:
        if not isinstance(edit, dict) or set(edit) != {'id', 'set', 'remove'}:
            raise ValueError('PATCH_EDIT_FIELDS')
        ident, values, remove = edit['id'], edit['set'], edit['remove']
        if not isinstance(ident, str) or ident not in by_id or ident in seen:
            raise ValueError('PATCH_UNKNOWN_OR_REPEATED_ID')
        seen.add(ident)
        if not isinstance(values, dict) or not isinstance(remove, list) or not all(isinstance(k, str) for k in remove):
            raise ValueError('PATCH_STYLE_FIELDS')
        fields = set(values) | set(remove)
        if set(values).intersection(remove) or len(set(remove)) != len(remove) or fields-set(PIXELS)-set(ALIGN):
            raise ValueError('PATCH_UNSUPPORTED_STYLE')
        node = by_id[ident]
        if ident in root_ids and fields.intersection(ROOT_FRAME):
            raise ValueError('PATCH_FIXED_GROUP_FRAME')
        if node['kind'] == 'text' and fields.intersection({'width', 'height', 'minHeight', 'minWidth', 'maxWidth'}):
            raise ValueError('PATCH_FIXED_TEXT_SIZE')
        if any(type(v) in (int, float) and not math.isfinite(v) for v in values.values()):
            raise ValueError('PATCH_NONFINITE_STYLE')
        style = node['style']
        for key in remove:
            style.pop(key, None)
        style.update(values)
    return revised
