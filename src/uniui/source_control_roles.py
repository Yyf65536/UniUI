"""Opt-in frozen pre-fit label responsibility, never a source-role oracle.

An icon caption and an inner button label may share semantic_item, but the
former must not be forced inside an icon. Capture RAW containment before any
source fit; retain an originally inner label's surface obligation afterwards.
No coordinates, content, source confidence, retries or score are changed.
"""
from copy import deepcopy

from .group_checkpoints import digest
from .local_geometry_edits import canonical_children

CONTRACT = 'source_prefit_label_responsibility_v1'


def validate_config(config):
    flag = config.get('source_control_role_contract')
    if flag not in (None, CONTRACT):
        raise ValueError('UNKNOWN_SOURCE_CONTROL_ROLE_CONTRACT')
    if flag and any(config.get(k) != v for k, v in {
        'source_pipeline_revision': 'source_execution_v6',
        'grouping_mode': 'grounded_v1',
        'source_control_occurrence_contract': 'source_control_occurrence_v1',
        'source_span_phase_contract': 'source_span_before_control_v1',
        'local_coordinate_contract': 'declared_source_frame_v1',
        'local_skeleton_schema_contract': 'source_shallow_schema_v1',
        'local_structure': 'semantic_leaves_v1',
    }.items()):
        raise ValueError('SOURCE_CONTROL_ROLE_REQUIRES_BOUND_PREFIT_CONTROL_SHALLOW')
    return flag


def signature(node):
    p = node.get('properties', {})
    return {'id': node['id'], 'type': node['type'],
            'responsibility_metadata': {k: deepcopy(p[k]) for k in
                ('text', 'semantic_item', 'textDelegate') if k in p}}


def bind_roles(children, parent, source_bindings):
    from source_control_occurrence import declarations, inside
    canonical_children(children)
    rows = declarations(children, parent['style']['offset'])
    # Only the unsound unique-peer fallback is replaced. Raw containment is a
    # declaration, not verified physical surface fidelity; its obligation stays.
    for row in rows:
        if row['kind'] == 'surface_label' and not inside(row['label_box'], row['box']):
            sid, lid = row['node_ids']
            row.update(kind='independent_label', node_ids=[lid], control=False,
                       position_required=True, box=deepcopy(row['label_box']),
                       noncontaining_semantic_peer_id=sid,
                       role_certainty='not_inferred_from_shared_semantic_item')
    data = {'schema': CONTRACT, 'raw_children': deepcopy(children),
            'raw_sha256': digest(children), 'parent': deepcopy(parent),
            'source_bindings': deepcopy(source_bindings), 'roles': rows,
            'node_signatures': [signature(n) for n in children],
            'policy': 'Freeze normalized RAW, canonical GROUP-frame responsibility '
                'before bounds/span. Explicit buttons/delegates and raw-containing '
                'surface-label obligations remain; a noncontaining semantic peer '
                'does not establish inner ownership. Its text still has a required '
                'source position, but does not establish a control omission family. '
                'No source role certainty, model call or geometry correction.'}
    data['binding_sha256'] = digest(data)
    return data


def validate_binding(binding, parent, source_bindings):
    required = {'schema', 'raw_children', 'raw_sha256', 'parent', 'source_bindings',
                'roles', 'node_signatures', 'policy', 'binding_sha256'}
    if not isinstance(binding, dict) or set(binding) != required:
        raise ValueError('SOURCE_CONTROL_ROLE_BINDING_SCHEMA')
    unsigned = deepcopy(binding); recorded = unsigned.pop('binding_sha256', None)
    if (binding.get('schema') != CONTRACT or recorded != digest(unsigned)
            or binding.get('parent') != parent
            or binding.get('source_bindings') != source_bindings
            or binding != bind_roles(binding['raw_children'], parent, source_bindings)):
        raise ValueError('SOURCE_CONTROL_ROLE_BINDING_DRIFT')


def role_declarations(children, parent, binding):
    from source_control_occurrence import rect
    validate_binding(binding, parent, binding['source_bindings'])
    canonical_children(children)
    nodes = {n['id']: n for n in children}
    for saved in binding['node_signatures']:
        if saved['id'] not in nodes or signature(nodes[saved['id']]) != saved:
            raise ValueError('SOURCE_CONTROL_ROLE_METADATA_OR_ID_DRIFT:' + saved['id'])
    origin = parent['style']['offset']
    rows = deepcopy(binding['roles'])
    for row in rows:
        row['box'] = rect(nodes[row['node_ids'][0]], origin)
        if row['kind'] == 'surface_label':
            row['label_box'] = rect(nodes[row['node_ids'][1]], origin)
        elif row['kind'] == 'independent_label':
            row['label_box'] = deepcopy(row['box'])
    old_ids = {n['id'] for n in binding['node_signatures']}
    # An originally missing source label can be added by the EXISTING full
    # envelope repair. Preserve prior obligations and reject cross-old/new role
    # reconstruction, rather than blanket-forbidding omission repair.
    added = [n for n in children if n['id'] not in old_ids]
    if added:
        rows.extend(bind_roles(added, parent, binding['source_bindings'])['roles'])
    return rows
