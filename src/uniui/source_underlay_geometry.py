"""Opt-in source interior color-end derivation for an existing plain underlay.

Only height may change. This is not a widget extent/role estimator, invalid-group
repair, acceptance override, new source observation, or output-score feedback.
"""
from copy import deepcopy
import math

from .group_checkpoints import digest
from .source_region_evidence import CONTRACT as REGION_CONTRACT, PARAMETERS as REGION_PARAMETERS

CONTRACT = 'source_interior_underlay_height_v1'
PARAMETERS = {'maximum_color_channel_delta': 16, 'minimum_parent_height_fraction': .8,
    'minimum_height_conflict': 4, 'frame_tolerance': 2,
    'minimum_interior_margin': 4, 'minimum_adjoining_band_height': 4,
    'minimum_adjoining_color_channel_contrast': 16}


def validate_config(config):
    flag = config.get('source_underlay_geometry_contract')
    if flag not in (None, CONTRACT):
        raise ValueError('UNKNOWN_SOURCE_UNDERLAY_GEOMETRY_CONTRACT')
    if flag and (not config.get('accepted_grouping_dir') or any(config.get(k) != v for k, v in {
        'source_pipeline_revision': 'source_execution_v6', 'grouping_mode': 'grounded_v1',
        'source_region_evidence_contract': REGION_CONTRACT,
        'source_inventory_gate_contract': 'source_inventory_gate_v1',
        'source_control_occurrence_contract': 'source_control_occurrence_v1',
        'source_span_phase_contract': 'source_span_before_control_v1',
        'source_surface_follow_contract': 'source_coupled_surface_follow_v1',
        'local_coordinate_contract': 'declared_source_frame_v1',
        'local_skeleton_schema_contract': 'source_shallow_schema_v1',
        'local_structure': 'semantic_leaves_v1',
    }.items())):
        raise ValueError('SOURCE_UNDERLAY_REQUIRES_BOUND_REGION_SOURCE_GATES_SHALLOW')
    return flag


def validate_measurement(measurement, parent, source):
    source.check()
    if not isinstance(measurement, dict):
        raise ValueError('SOURCE_UNDERLAY_REQUIRES_OWNED_MEASUREMENT')
    unsigned = deepcopy(measurement); signature = unsigned.pop('measurement_sha256', None)
    s = parent['style']; x, y = s['offset']
    if (measurement.get('schema') != REGION_CONTRACT or signature != digest(unsigned)
            or measurement.get('parameters') != REGION_PARAMETERS
            or measurement.get('group_id') != parent['id']
            or measurement.get('canvas') != list(source.canvas)
            or measurement.get('native_sha256') != source.manifest['native_sha256']
            or measurement.get('source_bindings') != source.bindings
            or measurement.get('parent_page_xyxy') != [x, y, x+s['width'], y+s['height']]
            or measurement.get('measurement_uses_dsl_output_or_scores') is not False):
        raise ValueError('SOURCE_UNDERLAY_MEASUREMENT_BINDING_DRIFT')


def gates(children, parent, source, evidence):
    from .grouping import validate_local
    from .local_structure import structure_errors
    from .local_object_contract import independent_property_errors
    from .source_execution_contract import normalize_weights, executable_errors
    from source_inventory_gate import validate_source_inventory
    from source_control_occurrence import validate_control_occurrences
    normalized, _ = normalize_weights(children)
    return {'local': validate_local(children, parent)[0],
        'structure': structure_errors(children, 'semantic_leaves_v1'),
        'property': independent_property_errors(normalized, actionable=True),
        'executable': executable_errors(normalized, parent),
        'inventory': validate_source_inventory(children, parent, source.ocr, source.items, source.canvas, evidence)[0],
        'control': validate_control_occurrences(children, parent, source.ocr, source.items, source.canvas, evidence)[0]}


def propose(children, parent, measurement):
    """Existing source-bound facts only; caller must keep all original gates."""
    proof = {'status': 'abstained', 'changes': []}
    def abstain(reason):
        return deepcopy(children), dict(proof, reason=reason)
    try:
        w, h = parent['style']['width'], parent['style']['height']; eligible = []
        tol = PARAMETERS['frame_tolerance']
        for node in children:
            style = node.get('style', {}); props = node.get('properties', {})
            if (node.get('type') != 'container' or node.get('children') or props.get('text')
                    or any(k in style or k in props for k in ('borderRadius', 'borderWidth',
                        'borderColor', 'backgroundGradient', 'opacity', 'textBox', 'textDelegate',
                        'chartGeometry', 'chartRequest'))):
                continue
            x, y = style['offset']; width, height = style['width'], style['height']
            if (any(type(v) not in (int, float) or not math.isfinite(v) for v in (x, y, width, height))
                    or abs(x) > tol or abs(y) > tol or abs(width-w) > tol
                    or height < PARAMETERS['minimum_parent_height_fraction']*h):
                continue
            color = style.get('backgroundColor')
            if isinstance(color, str) and len(color) == 7 and color.startswith('#'):
                eligible.append((node, [int(color[i:i+2], 16) for i in (1, 3, 5)]))
        if len(eligible) != 1:
            return abstain('not_one_plain_nearly_full_group_underlay')
        node, color = eligible[0]; matches = []
        for region in measurement['regions']:
            x, y, rw, rh = region['group_xywh']
            if (any(type(v) not in (int, float) or not math.isfinite(v) for v in (x, y, rw, rh))
                    or min(rw, rh) <= 0 or abs(x) > tol or abs(rw-w) > tol
                    or abs(y-node['style']['offset'][1]) > tol
                    or 'bottom' in region['crop_edge_contacts']
                    or not y+rh < h-PARAMETERS['minimum_interior_margin']
                    or max(abs(a-b) for a, b in zip(color, region['color_rgb'])) > PARAMETERS['maximum_color_channel_delta']):
                continue
            same = [b for b in measurement['row_bands'] if b['color_rgb'] == region['color_rgb']
                and abs(b['group_y_interval'][0]-y) <= tol
                and abs(b['group_y_interval'][1]-(y+rh)) <= tol]
            adjacent = [b for b in measurement['row_bands']
                if abs(b['group_y_interval'][0]-(y+rh)) <= tol
                and b['group_y_interval'][1]-b['group_y_interval'][0] >= PARAMETERS['minimum_adjoining_band_height']
                and max(abs(a-z) for a, z in zip(b['color_rgb'], region['color_rgb'])) >= PARAMETERS['minimum_adjoining_color_channel_contrast']]
            if len(same) == 1 and len(adjacent) == 1:
                matches.append((region, same[0], adjacent[0]))
        if len(matches) != 1:
            return abstain('no_unique_interior_component_and_contrastive_band')
        region, same, adjacent = matches[0]
        height = region['group_xywh'][1]+region['group_xywh'][3]-node['style']['offset'][1]
        if height <= 0 or abs(height-node['style']['height']) < PARAMETERS['minimum_height_conflict']:
            return abstain('no_substantial_height_conflict')
        value = deepcopy(children); target = next(n for n in value if n['id'] == node['id'])
        target['style']['height'] = height
        proof.update(status='proposed_not_accepted', changes=[{'node_id': node['id'],
            'path': 'style.height', 'before': node['style']['height'], 'after': height,
            'source_component': region, 'source_row_band': same,
            'adjoining_contrastive_band': adjacent}], only_existing_height_changed=True)
        return value, proof
    except (KeyError, TypeError, ValueError, OverflowError):
        return abstain('unsupported_or_invalid_underlay')


def derive(children, parent, measurement, source, evidence):
    validate_measurement(measurement, parent, source)
    proof = {'schema': CONTRACT, 'parameters': deepcopy(PARAMETERS),
        'measurement_sha256': measurement['measurement_sha256'],
        'source_bindings': deepcopy(source.bindings), 'before_digest': digest(children),
        'status': 'abstained', 'changes': [], 'new_api_calls': 0, 'new_font_probes': 0,
        'limits': 'Only existing plain underlay height from an observed interior contrastive color end. '
            'Not complete out-of-crop extent, role, visual gain or invalid-group recovery. '
            'No clamp, insertion/deletion, change of text/color/position/width, gate relaxation or extra retry.'}
    before = gates(children, parent, source, evidence); proof['original_gates_before'] = before
    if any(before.values()):
        value = deepcopy(children); proof['reason'] = 'original_group_invalid_no_recovery'
    else:
        proposed, proposal = propose(children, parent, measurement); proof['proposal'] = proposal
        restored=deepcopy(proposed)
        for change in proposal['changes']:
            if change.get('path')!='style.height':raise RuntimeError('SOURCE_UNDERLAY_UNAUTHORIZED_FIELD')
            targets=[n for n in restored if n['id']==change['node_id']]
            if len(targets)!=1 or targets[0]['style']['height']!=change['after']:
                raise RuntimeError('SOURCE_UNDERLAY_CHANGE_PROOF_DRIFT')
            targets[0]['style']['height']=change['before']
        if restored!=children:raise RuntimeError('SOURCE_UNDERLAY_UNRELATED_CHANGE')
        after = gates(proposed, parent, source, evidence); proof['original_gates_on_proposal'] = after
        if any(after.values()):
            value = deepcopy(children); proof['reason'] = 'proposal_rejected_by_original_gates'
        else:
            value = proposed; proof.update(status='derived' if proposal['changes'] else 'abstained',
                changes=proposal['changes'], reason=proposal.get('reason', 'source_interior_height'))
    proof['after_digest'] = digest(value); source.check()
    return value, proof
