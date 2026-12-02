"""Opt-in skeleton-only schema and read-only nesting repair diagnostics.

No flattening, guessed coordinate conversion or repair of model data happens here.
The existing frame, source, executable and inventory validators remain authoritative.
"""
from .io_utils import stringify_json

CONTRACT = 'source_shallow_schema_v1'
SPEC = 'dsl_synthesis/source_shallow_spec.md'


def nesting_diagnostics(response):
    """Identify offending direct primitives, bounded independently of prompt size."""
    children = response.get('children', []) if isinstance(response, dict) else []
    if not isinstance(children, list):
        children = []
    examples = []
    count = 0
    for i, node in enumerate(children):
        if not isinstance(node, dict) or not node.get('children'):
            continue
        count += 1
        if len(examples) >= 8:
            continue
        nested = node['children']
        examples.append({'path': f'children[{i}].children', 'node_id': node.get('id'),
            'node_type': node.get('type'),
            'descendant_ids': [n.get('id') for n in nested[:8] if isinstance(n, dict)]
                if isinstance(nested, list) else [],
            'immediate_descendants': len(nested) if isinstance(nested, list) else None})
    return {'schema': CONTRACT, 'nested_direct_primitives': count, 'examples': examples,
        'policy': 'Diagnostics only. Input unchanged; no offset interpretation or flattening.'}


def shallow_repair_prompt(response):
    return ('\nDIRECT PRIMITIVE REPAIR: DECLARED_FRAME_SHALLOW_ONLY means a primitive '
        'contains descendants, not that the JSON envelope is missing. The following '
        'paths are illegal:\n' + stringify_json(nesting_diagnostics(response)) +
        '\nReconstruct the affected items as DIRECT primitives using the source crop: '
        'either a single button with properties.text (optional inner textBox), or a '
        'text-free container surface plus separate text/icon siblings with the same '
        'semantic_item. ALL sibling style.offset values use the declared group_px/'
        'canvas_px frame. Re-read the source positions; do not assume the prior '
        'nested offsets are group-relative or blindly copy them. Do not automatically '
        'sum offsets. Omit children on every primitive. Retain readable text, rows, '
        'colors, controls and independent plot requests. Update inventory.leaf_ids '
        'to the new direct ids; no references to deleted nested nodes. Return the '
        'FULL coordinate_frame,inventory,children object, not a patch. Repeating '
        'the same nested response cannot pass validation.\n')
