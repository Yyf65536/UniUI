"""Opt-in, source-bound underlay translation after the existing span fitter.

This is a derivation stage, not an acceptance override or source-surface extent
estimator. It adds no source observation, font probe, model call or repair.
"""
from copy import deepcopy
import math

from .group_checkpoints import digest

CONTRACT = 'source_coupled_surface_follow_v1'


def validate_config(config):
    flag = config.get('source_surface_follow_contract')
    if flag not in (None, CONTRACT):
        raise ValueError('UNKNOWN_SOURCE_SURFACE_FOLLOW_CONTRACT')
    if flag and any(config.get(k) != v for k, v in {
        'source_pipeline_revision': 'source_execution_v6',
        'source_span_phase_contract': 'source_span_before_control_v1',
        'source_control_occurrence_contract': 'source_control_occurrence_v1',
        'local_coordinate_contract': 'declared_source_frame_v1',
        'local_skeleton_schema_contract': 'source_shallow_schema_v1',
        'local_structure': 'semantic_leaves_v1',
    }.items()):
        raise ValueError('SURFACE_FOLLOW_REQUIRES_BOUND_SOURCE_SPAN_CONTROL_SHALLOW')


def box(node):
    s = node['style']; offset = s['offset']; w, h = s['width'], s['height']
    values = [*offset, w, h]
    if (len(offset) != 2 or any(type(v) not in (int, float) or not math.isfinite(v) for v in values)
            or min(w, h) <= 0 or not all(math.isfinite(v) for v in (offset[0]+w, offset[1]+h))):
        raise ValueError('SURFACE_FOLLOW_INVALID_BOX')
    return values


def contains_axis(inner, outer, axis):
    return (inner[axis] >= outer[axis]-2
            and inner[axis]+inner[axis+2] <= outer[axis]+outer[axis+2]+2)


def propose(raw, fitted, parent, conflict, change):
    """One uniquely attributed pair; the caller recomputes all source conflicts."""
    proof = {'status': 'abstained', 'changes': []}
    def abstain(reason):
        return deepcopy(fitted), dict(proof, reason=reason)
    try:
        ids = conflict['node_ids']; literal = conflict['text']
        if conflict['kind'] != 'geometry' or len(ids) != 2 or len(set(ids)) != 2:
            return abstain('not_two_unique_geometry_owners')
        before = {n['id']: n for n in raw}; after = {n['id']: n for n in fitted}
        if (len(before) != len(raw) or len(after) != len(fitted)
                or [n['id'] for n in raw] != [n['id'] for n in fitted]):
            return abstain('identity_or_order_changed')
        pair = [before[i] for i in ids]
        labels = [n for n in pair if n.get('type') == 'text'
                  and n.get('properties', {}).get('text') == literal]
        surfaces = [n for n in pair if n.get('type') == 'container'
                    and not n.get('properties', {}).get('text')]
        if len(labels) != 1 or len(surfaces) != 1:
            return abstain('unsupported_responsibility_types')
        label, surface = labels[0], surfaces[0]; lid, sid = label['id'], surface['id']
        semantic = label['properties'].get('semantic_item')
        if (not semantic or surface.get('properties', {}).get('semantic_item') != semantic
                or sum(n.get('properties', {}).get('semantic_item') == semantic for n in raw) != 2
                or any(n.get('children') or any(k in n.get('properties', {}) for k in
                    ('textBox', 'textDelegate', 'chartRequest', 'chartGeometry')) for n in pair)):
            return abstain('ambiguous_or_dependent_surface')
        if after[sid] != surface:
            return abstain('surface_changed_before_follow')
        support = change.get('independent_witnesses', [])
        if (change.get('id') != lid or change.get('before') != label or change.get('after') != after[lid]
                or change.get('occurrence') != conflict['source_occurrence']
                or not any(w.get('id') == conflict['witness']
                           and w.get('occurrence') == conflict['source_occurrence'] for w in support)):
            return abstain('no_matching_bound_span_fit_and_source_witness')
        # The existing fitter may add single_line, but not alter any literal,
        # ownership, color, weight or unrelated metadata. Keep its after-state.
        restored = deepcopy(after[lid]); restored['style'] = deepcopy(label['style'])
        allowed_fit_styles = {'offset', 'width', 'height', 'fontSize', 'lineHeight', 'textAlign'}
        if any(after[lid]['style'].get(k) != label['style'].get(k)
               for k in set(after[lid]['style']) | set(label['style']) if k not in allowed_fit_styles):
            return abstain('source_fit_changed_unrelated_style')
        props = restored.get('properties', {})
        if props.get('textFlow') == 'single_line':
            if 'textFlow' in label['properties']: props['textFlow'] = label['properties']['textFlow']
            else: props.pop('textFlow')
        if restored != label:
            return abstain('source_fit_changed_unrelated_content')
        original_surface, original_label, fitted_label = box(surface), box(label), box(after[lid])
        if not all(contains_axis(original_label, original_surface, a) for a in (0, 1)):
            return abstain('raw_label_not_inside_declared_surface')
        offset = list(original_surface[:2]); axes = []
        for a in (0, 1):
            if contains_axis(fitted_label, original_surface, a): continue
            offset[a] += fitted_label[a]+fitted_label[a+2]/2-original_label[a]-original_label[a+2]/2
            axes.append(a)
        if not axes: return abstain('no_broken_axis_after_span_fit')
        proposed = [*offset, *original_surface[2:]]
        if not all(math.isfinite(v) for v in (*proposed, offset[0]+proposed[2], offset[1]+proposed[3])):
            return abstain('nonfinite_translation')
        if not all(contains_axis(fitted_label, proposed, a) for a in (0, 1)):
            return abstain('requires_resize')
        bounds = box({'style': dict(parent['style'], offset=[0, 0])})
        if not all(contains_axis(proposed, bounds, a) for a in (0, 1)):
            return abstain('outside_owned_group_no_clamp')
        value = deepcopy(fitted); next(n for n in value if n['id'] == sid)['style']['offset'] = offset
        check = deepcopy(value); next(n for n in check if n['id'] == sid)['style']['offset'] = surface['style']['offset']
        if check != fitted: raise ValueError('SURFACE_FOLLOW_UNRELATED_CHANGE')
        return value, {'status': 'proposed_pending_source_gate', 'changes': [{
            'node_id': sid, 'label_id': lid, 'path': 'style.offset', 'before': original_surface[:2],
            'after': offset, 'axes': axes, 'raw_label_frame_xywh': original_label,
            'fitted_label_frame_xywh': fitted_label}], 'dimensions_styles_content_unchanged': True}
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        return abstain('unsupported_or_invalid_evidence:'+str(exc))


def follow(raw, fitted, parent, span, ocr, items, canvas, evidence):
    """Replayable without probes/API; no change unless the SAME source gate clears."""
    from source_control_occurrence import validate_control_occurrences
    from .grouping import validate_local
    from .local_structure import structure_errors
    value = deepcopy(fitted)
    audit = {'schema': CONTRACT, 'raw_digest': digest(raw), 'fitted_digest': digest(fitted),
        'parent_digest': digest(parent), 'span_digest': digest(span), 'evidence_digest': digest(evidence),
        'source_ocr_digest': digest(ocr), 'source_items_digest': digest(items), 'canvas': list(canvas),
        'proposals': [], 'changes': [], 'status': 'unchanged',
        'policy': 'Existing two-node container/text pair, raw containment and unique owned corroborated '
            'source occurrence. Only axes broken by the recorded span fit may translate the existing '
            'underlay by label-center displacement. No resizing, clamp, insertion, deletion, new source '
            'observation, probe, API call, retry or score input. All downstream original validators run; '
            'not a source surface extent/fidelity or entire-page success proof.'}
    errors, _ = validate_local(fitted, parent)
    errors += structure_errors(fitted, 'semantic_leaves_v1')
    if errors:
        return value, dict(audit, status='abstained', reason='invalid_local_structure', result_digest=digest(value))
    changes = span.get('changes', [])
    if (span.get('schema') != 'source-supported-span-geometry-v2'
            or len({c['id'] for c in changes}) != len(changes)):
        return value, dict(audit, status='abstained', reason='no_unique_recorded_span_fit', result_digest=digest(value))
    reconstructed = deepcopy(raw); by_id = {n['id']: n for n in reconstructed}
    for c in changes:
        if c['id'] not in by_id or by_id[c['id']] != c['before']:
            raise ValueError('SURFACE_FOLLOW_SPAN_BEFORE_DRIFT')
        by_id[c['id']].clear(); by_id[c['id']].update(deepcopy(c['after']))
    if reconstructed != fitted: raise ValueError('SURFACE_FOLLOW_SPAN_AFTER_DRIFT')
    before_errors, controls = validate_control_occurrences(value, parent, ocr, items, canvas, evidence)
    audit['before_control_errors'] = before_errors
    for conflict in controls['conflicts']:
        matching = [c for c in changes if c['id'] in conflict['node_ids']]
        if len(matching) != 1: continue
        candidate, proof = propose(raw, value, parent, conflict, matching[0])
        proof['witness'] = conflict['witness']
        if proof['changes']:
            remaining, gate = validate_control_occurrences(candidate, parent, ocr, items, canvas, evidence)
            old_remaining, old_gate = validate_control_occurrences(value, parent, ocr, items, canvas, evidence)
            if (any(c['witness'] == conflict['witness'] for c in gate['conflicts'])
                    or not set(remaining).issubset(old_remaining)
                    or len(gate['checked']) < len(old_gate['checked'])):
                proof.update(status='abstained', reason='original_source_gate_not_resolved_or_new_conflict', changes=[])
            else:
                value = candidate; proof['status'] = 'derived_pending_downstream_validators'
                audit['changes'].extend(deepcopy(proof['changes']))
        audit['proposals'].append(proof)
    audit['after_control_errors'], _ = validate_control_occurrences(value, parent, ocr, items, canvas, evidence)
    audit.update(status='derived_pending_downstream_validators' if audit['changes'] else 'unchanged',
                 result_digest=digest(value))
    return value, audit
