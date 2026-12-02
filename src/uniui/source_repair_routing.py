"""Opt-in source-coupled repair representation, with bounded programmatic merge.

One existing repair, not a new retry loop. No chosen coordinates, score input,
content invention or gate relaxation. Unlisted raw values remain unchanged.
"""
from copy import deepcopy
import json
import math

from .local_component_edits import component_repair_spec, geometry_feasibility
from .local_geometry_edits import canonical_children

CONTRACT = 'source_coupled_repair_routing_v1'
GROUP_WITNESS_CONTRACT = 'source_coupled_repair_routing_v2'


def format_preflight_prompt(initial_prompt, contract, box_contract=None):
    if contract != GROUP_WITNESS_CONTRACT:
        return initial_prompt
    value=initial_prompt + (
        '\nFINAL FORMAT SELF-CHECK (do this silently before emitting the JSON): '
        'Give every distinct leaf its own unique ID, preferably n000,n001,n002 '
        'in children order. A surface and its image/text foreground are different '
        'leaves even if they share semantic_item; never reuse one ID for both. '
        'Inventory references must use those actual IDs. Emit each JSON key exactly '
        'once, double-quote every string, and use only finite numeric values for '
        'width,height and style.offset:[x,y]. Never output a word (such as butt), '
        'an expression, a placeholder, or an unquoted enum in a numeric field. '
        'Do not delete content to pass format checks. No explanation or self-check '
        'text in the response; return the complete source envelope only.')
    if box_contract:
        from .source_box_skeleton import CONTRACT as BOX_CONTRACT
        if box_contract!=BOX_CONTRACT:raise ValueError('UNKNOWN_SOURCE_BOX_SKELETON_CONTRACT')
        value=value.replace('width,height and style.offset:[x,y]',
            'box:[left,top,right,bottom]; style must not contain offset,width,height')
    return value


def _group_ink(box, origin):
    if (not isinstance(box, list) or len(box) != 4
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in box)
            or min(box[2:]) <= 0):
        raise ValueError('ROUTING_INVALID_SOURCE_INK')
    return [box[0] - origin[0], box[1] - origin[1], *box[2:]]


def decide(children, parent, errors, contract=CONTRACT):
    """Choose a prospective response representation, never a target geometry.

    First require the existing component attribution. Ordinary independent
    errors retain the existing route. Reconsider the full SOURCE envelope for
    an explicitly coupled surface/label, a preserved inner text/delegate box,
    or geometry permissions whose potential field count exceeds the existing
    24-edit cap. This last test does NOT claim no offset-only solution exists.
    Unknown/unattributed issues keep the existing fallback, not new authority.
    """
    if contract not in (CONTRACT, GROUP_WITNESS_CONTRACT):
        raise ValueError('UNKNOWN_SOURCE_REPAIR_ROUTING_CONTRACT')
    result = {'schema': contract, 'route': 'existing_component',
        'reasons': [], 'attributed_node_ids': [], 'source_witnesses': [],
        'policy': 'Representation routing only. Exactly the existing one group repair; '
            'no additional calls, score input, chosen coordinate, clamp, deletion '
            'or inferred widget box. Full source/executable gates remain required.'}
    try:
        spec = component_repair_spec(children, parent, errors)
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        result.update(route='existing_fallback', attribution_error=str(exc))
        return result
    nodes = {n['id']: n for n in children}
    fields = [f for f in spec['allowed_fields'] if f['path'].startswith('style.')]
    identities = sorted({f['node_id'] for f in fields})
    result['attributed_node_ids'] = identities
    result['geometry_field_permission_count'] = len(fields)
    for identity in identities:
        properties = nodes[identity].get('properties', {})
        if 'textBox' in properties or 'textDelegate' in properties:
            result['reasons'].append({'kind': 'preserved_inner_text_dependency',
                'node_id': identity,
                'declared_dependency': {k: deepcopy(properties[k])
                    for k in ('textBox', 'textDelegate') if k in properties},
                'explanation': 'Changing the surface alone can invalidate an '
                    'unlisted inner text/delegate relation. Recheck joint source '
                    'geometry, including partial visibility; do not shrink or '
                    'move it merely to make containment pass.'})
    if len(fields) > 24:
        result['reasons'].append({'kind': 'broad_geometry_responsibility',
            'geometry_nodes': len(identities), 'permitted_fields': len(fields),
            'existing_component_edit_cap': 24,
            'explanation': 'Many independent fields may belong to a coupled '
                'repeated/partial SOURCE layout. Replan the owned region once; '
                'do not compress a whole row to fit. Offset-only patches may '
                'still be feasible; this is routing, not an infeasibility proof.'})
    for error in errors:
        if not error.startswith('SOURCE_CONTROL_GEOMETRY_CONFLICT:'):
            continue
        issue = json.loads(error.split(':', 1)[1])
        ids, literal = issue['node_ids'], issue.get('literal')
        if (len(ids) != 2 or not isinstance(literal, str)
                or sum(nodes[i].get('properties', {}).get('text') == literal for i in ids) != 1):
            continue
        try:
            origin = parent['style']['offset']
            if (not isinstance(origin, list) or len(origin) != 2
                    or any(type(v) not in (int, float) or not math.isfinite(v) for v in origin)):
                raise ValueError('ROUTING_INVALID_GROUP_ORIGIN')
            witness = {'literal': literal, 'responsible_ids': list(ids),
                'approximate_group_ink_xywh': _group_ink(issue.get('source_box_canvas_xywh'), origin),
                'independent_approximate_group_ink_xywh': _group_ink(
                    issue.get('independent_source_box_canvas_xywh'), origin),
                'confidence_unmodified': issue.get('source_ocr_confidence'),
                'raw_responsibility': [{'node_id': i, 'type': nodes[i].get('type'),
                    'group_xywh': [*nodes[i]['style']['offset'],
                        nodes[i]['style']['width'], nodes[i]['style']['height']],
                    'text': nodes[i].get('properties', {}).get('text')} for i in ids],
                'limits': 'Both boxes are fallible glyph ink, NOT a surface size '
                    'or selected target. The prior early span fitter may have '
                    'changed a label; raw positions here are the repair base.'}
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            # Do not let malformed added guidance broaden an existing route.
            result.update(route='existing_fallback', attribution_error=str(exc),
                reasons=[], source_witnesses=[])
            return result
        result['source_witnesses'].append(witness)
        result['reasons'].append({'kind': 'source_surface_label_pair', 'node_ids': list(ids),
            'explanation': 'Containment alone cannot establish the own-label '
                'association. Re-read source in GROUP coordinates; reconcile '
                'surface/text responsibility without copying glyph ink as a widget.'})
    if contract == GROUP_WITNESS_CONTRACT:
        from .source_control_witness import witnesses
        single = witnesses(children, parent, errors)
        result['single_owner_witness_contract'] = single['schema']
        result['single_owner_witness_abstentions'] = single['abstentions']
        result['source_witnesses'].extend(single['witnesses'])
        for witness in single['witnesses']:
            result['reasons'].append({'kind': 'single_owner_source_ink',
                'node_id': witness['node_id'],
                'explanation': 'One verified literal owner has a source-position '
                    'conflict. Compare existing ink and inner text geometry in '
                    'GROUP units; re-read the crop to reconcile the responsible '
                    'surface. The ink is not a selected widget target.'})
    if result['reasons']:
        result['route'] = 'bounded_source_envelope'
    return result


def validate_routing_config(config):
    contract = config.get('local_source_repair_routing_contract')
    if contract not in (None, CONTRACT, GROUP_WITNESS_CONTRACT):
        raise ValueError('UNKNOWN_SOURCE_REPAIR_ROUTING_CONTRACT')
    if contract and any(config.get(k) != v for k, v in {
            'local_repair_mode': 'component_patch_v1',
            'local_coordinate_contract': 'declared_source_frame_v1',
            'local_structure': 'semantic_leaves_v1',
            'source_content_contract': 'source_execution_v2',
            'local_component_geometry_contract': 'per_node_feasible_geometry_v1'}.items()):
        raise ValueError('SOURCE_REPAIR_ROUTING_REQUIRES_DECLARED_COMPONENT_SOURCE_GEOMETRY')
    return contract


def _same(a, b):
    # JSON integer/float formatting may differ; bool is never a numeric alias.
    if type(a) in (int, float) and type(b) in (int, float):
        return a == b
    if type(a) != type(b):
        return False
    if isinstance(a, dict):
        return set(a) == set(b) and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def build_replan_spec(children, parent, errors, validated_children=None, contract=CONTRACT):
    decision = decide(children, parent, errors, contract)
    if decision['route'] != 'bounded_source_envelope':
        raise ValueError('SOURCE_REPLAN_NOT_SELECTED')
    existing = component_repair_spec(children, parent, errors)
    allowed = {(f['node_id'], f['path']) for f in existing['allowed_fields']}
    nodes = {n['id']: n for n in children}
    dependencies = []
    for identity in decision['attributed_node_ids']:
        props = nodes[identity].get('properties', {})
        if 'textBox' in props:
            allowed.add((identity, 'properties.textBox'))
            dependencies.append({'node_id': identity, 'kind': 'existing_textBox',
                'raw_inner_box': deepcopy(props['textBox']),
                'policy': 'Only this declared inner box and the responsible surface '
                    'geometry may be reconciled from source. Text/style/meaning unchanged.'})
        if 'textDelegate' in props:
            target = nodes.get(props['textDelegate'])
            if (nodes[identity].get('type') != 'button' or target is None
                    or target.get('type') != 'text'
                    or target.get('properties', {}).get('text') != props.get('text')
                    or 'textDelegate' in target.get('properties', {})):
                raise ValueError('SOURCE_REPLAN_AMBIGUOUS_DELEGATION')
            allowed.update((target['id'], 'style.'+k) for k in ('width','height','offset'))
            dependencies.append({'node_id': identity, 'kind': 'existing_textDelegate',
                'delegate_id': target['id'], 'policy': 'Explicit existing matching label '
                    'geometry only; do not change delegation, text or ownership.'})
    fitted = {n['id']: n for n in (validated_children or children)}
    states = []
    for identity in sorted({n for n, _ in allowed}):
        node = fitted.get(identity)
        if node is not None:
            states.append({'node_id': identity,
                'validated_group_xywh': [*node['style']['offset'],
                    node['style']['width'], node['style']['height']],
                'limits': 'Post-source-prevalidation diagnostic, not the repair base. '
                    'Preserve raw unlisted font/style values; the existing source stage '
                    'runs once again on the accepted proposal.'})
    result = {'schema': contract, 'route': decision, 'source_sha256': existing['source_sha256'],
        'allowed_fields': [{'node_id': n, 'path': p} for n, p in sorted(allowed)],
        'existing_dependencies': dependencies, 'validated_geometry_state': states,
        'geometry_feasibility': geometry_feasibility(children, parent, allowed),
        'errors': list(errors), 'group_size': existing['group_size'],
        'policy': 'FULL envelope response, BOUNDED merge. Same IDs/types/order/literals '
            'and all unlisted fields. Only attributed geometry plus its explicitly '
            'declared textBox/delegate geometry may change. No extra repair/crop/clip.'}
    if contract == GROUP_WITNESS_CONTRACT:
        result['source_control_group_origin_canvas_xy'] = list(parent['style']['offset'])
        result['source_witness_units'] = ('All approximate_group_ink_xywh and '
            'raw_*_group_xywh use GROUP pixels. Source PAGE origin is explicit; '
            'glyph ink is not a surface box. No automatic move or coordinate target.')
    return result


def replan_prompt(initial_prompt, children, spec):
    guidance = ''
    if spec['schema'] == GROUP_WITNESS_CONTRACT:
        guidance = ('\nGROUP SOURCE POSITION CHECK: the listed source witnesses '
            'have already had source_control_group_origin_canvas_xy subtracted. '
            'Do NOT subtract it again or mix canvas/native-detail coordinates. '
            'Compare raw_declared_inner_group_xywh with both source ink witnesses '
            'when present; center difference is diagnostic only, not a prescribed '
            'offset. Use the clean crop to decide any permitted change, keeping '
            'the inner box relative to its FINAL responsible surface. A bounds '
            'pass does not establish the correct source row. Retain unchanged '
            'geometry only if the source supports it; unsupported proposals will '
            'still fail the original source gate. No third call is available. ')
    return initial_prompt + guidance + (
        '\nSOURCE-COUPLED REPAIR RESPONSE CONTRACT overrides the initial response instructions. '
        'Return the FULL JSON object with exactly coordinate_frame,inventory,children, NOT edits. '
        'Use coordinate_frame="group_px". All style.offset values are canonical GROUP pixels. '
        'Re-read only the clean source region and reconcile the listed joint geometry. '
        'Keep EVERY existing ID, type, order, literal, semantic metadata and unlisted value '
        'from the IMMUTABLE RAW GROUP SOURCE below. Do not add/delete/reorder nodes, change '
        'text, font/style colors, erase textBox/delegation, invent content, or shrink/move '
        'an entire row merely to satisfy containment. Source-edge partial visibility '
        'does not justify filling unseen content. If no supported solution exists, '
        'return unchanged source; rejection remains a recorded result. '
        'Only allowed_fields can change. Preserve all other raw values even if a prior '
        'source-span fit changed a label; validated_geometry_state is diagnostic only. '
        'The old source/ownership/structure/executable gates run again. '
        'An approximate OCR ink witness is NOT a button box or selected target. '
        'Check preserved inner textBox/delegate containment jointly with the FINAL surface '
        'and all per-node geometry constraints. This is one existing repair, no new retry. '
        'Skeleton charts remain chartRequest, never chartGeometry. '
        '\nBOUNDED SOURCE REPLAN SPEC:\n') + json.dumps(spec, ensure_ascii=False, separators=(',', ':')) + (
        '\nIMMUTABLE RAW GROUP SOURCE:\n') + canonical_children(children)


def merge_replan(children, proposal, spec):
    import hashlib
    digest = lambda x: hashlib.sha256(canonical_children(x).encode()).hexdigest()
    if digest(children) != spec['source_sha256']:
        raise ValueError('SOURCE_REPLAN_STALE_BASE')
    canonical_children(proposal)  # Existing finite, shallow geometry/ID checks.
    if [n['id'] for n in children] != [n['id'] for n in proposal]:
        raise ValueError('SOURCE_REPLAN_IDS_OR_ORDER')
    allowed = {(f['node_id'], f['path']) for f in spec['allowed_fields']}
    merged = deepcopy(children); changes = []
    for original, proposed, result in zip(children, proposal, merged):
        candidate = deepcopy(proposed)
        for identity, path in sorted(allowed):
            if identity != original['id']:
                continue
            section, field = path.split('.')
            if field not in candidate.get(section, {}):
                raise ValueError('SOURCE_REPLAN_MISSING_ALLOWED_FIELD')
            value = candidate[section][field]
            if path == 'properties.textBox':
                if (not isinstance(value, list) or len(value) != 4
                        or any(type(v) not in (int,float) or not math.isfinite(v) for v in value)
                        or min(value[2:]) <= 0):
                    raise ValueError('SOURCE_REPLAN_TEXT_BOX')
            if not _same(original[section][field], value):
                result[section][field] = deepcopy(value)
                changes.append({'node_id': identity, 'path': path})
            candidate[section][field] = deepcopy(original[section][field])
        # Empty children is semantically empty, never retained as a new field.
        if candidate.get('children') == [] and 'children' not in original:
            del candidate['children']
        if not _same(original, candidate):
            raise ValueError('SOURCE_REPLAN_UNLISTED_CHANGE:' + original['id'])
    return merged, {'schema': spec['schema'], 'source_sha256': spec['source_sha256'],
        'result_sha256': digest(merged), 'changed_fields': changes,
        'unlisted_raw_values_preserved': True, 'ids_order_types_literals_preserved': True,
        'policy': 'Only authorized declared responsibility geometry merged. '
            'This does not establish source correctness or a passed original gate.'}
