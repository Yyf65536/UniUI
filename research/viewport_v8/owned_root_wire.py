"""Prospective transport: source-owned frame, model-owned internal layout.

Root framing was already fixed by the source compositor. This version makes
that ownership explicit before generation. It never strips dimensions/margins
from an existing response: those fields are rejected by the new wire schema.
Canonical leaf, typography, hierarchy and geometry constraints stay intact.
"""
from copy import deepcopy
from viewport_v3.contracts import schema_errors
from .source_schema import schema as previous_schema
from .diagnostics_v3 import validate as canonical_validate

HOST_FRAME_FIELDS = ('width', 'height', 'minWidth', 'maxWidth', 'minHeight',
                     'marginLeft', 'marginRight', 'marginTop', 'marginBottom', 'flex', 'alignSelf')


def schema(groups, entry):
    result = previous_schema(groups, entry)
    for value in result['properties']['groups']['properties'].values():
        properties = value['properties']['style']['properties']
        for key in HOST_FRAME_FIELDS:
            properties.pop(key, None)
        value['properties']['style']['description'] = (
            'Inside-frame layout and appearance only. Host supplies exact source width/height and zero outside margins. '
            'Place source internal offsets in padding or nested children; children retain the standard style vocabulary.')
    return result


def validate(value, groups, shallow, entry):
    errors = schema_errors(value, schema(groups, entry), 'owned_root_wire')
    if errors:
        return {'raw_wire_valid': False, 'raw_wire_errors': errors, 'normalizations': [],
                'canonical_valid': False, 'source_contract_valid': False,
                'pipeline_valid': False, 'canonical': None, 'issues': errors,
                'root_binding': None}
    expanded = deepcopy(value)
    receipt = []
    for group in groups:
        b = group['box']; style = expanded['groups'][group['id']]['style']
        dimensions = {'width': b[2]-b[0], 'height': b[3]-b[1]}
        assert not set(style).intersection(HOST_FRAME_FIELDS)
        style.update(dimensions)
        receipt.append({'group': group['id'], 'source_box': b,
                        'inserted_host_frame': dimensions, 'output_fields_removed': []})
    result = canonical_validate(expanded, groups, shallow, entry)
    result['root_binding'] = {'transport': 'source-owned-root-v1', 'groups': receipt,
                             'all_model_nodes_and_supplied_styles_unchanged': True,
                             'outer_ownership_or_geometry_tolerance_changed': False,
                             'old_response_conversion_performed': False}
    return result
