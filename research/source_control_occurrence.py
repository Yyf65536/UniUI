"""Source-only label/control conflicts, not automatic coordinate correction.

Two fallible source observations must agree on one complete, uniquely owned
occurrence. Control geometry can be challenged, but is never inferred from an
OCR ink rectangle. Missing labels require an already observed repeated control
family plus a source detector footprint; this is not general OCR completeness.
"""
from copy import deepcopy
import json

from source_ocr_grounding import normal, occurrences, valid_box
from uniui.source_witness import colocated

CONTRACT = 'source_control_occurrence_v1'


def rect(node, origin=(0, 0)):
    s = node['style']
    return [s['offset'][0]+origin[0], s['offset'][1]+origin[1], s['width'], s['height']]


def inside(inner, outer, tolerance=2):
    return (inner[0] >= outer[0]-tolerance and inner[1] >= outer[1]-tolerance
            and inner[0]+inner[2] <= outer[0]+outer[2]+tolerance
            and inner[1]+inner[3] <= outer[1]+outer[3]+tolerance)


def surface(node):
    return (node.get('type') in ('container', 'card') and not node.get('children')
            and min(node['style']['width'], node['style']['height']) >= 12
            and any(k in node.get('style', {}) for k in ('backgroundColor', 'borderWidth')))


def contains_center(ink, outer, tolerance=2):
    x, y = ink[0]+ink[2]/2, ink[1]+ink[3]/2
    return outer[0]-tolerance <= x <= outer[0]+outer[2]+tolerance and outer[1]-tolerance <= y <= outer[1]+outer[3]+tolerance


def declarations(children, origin):
    """Unify explicit delegation/surface-label ownership; never remove nodes."""
    by_id = {n['id']: n for n in children}
    declarations = []
    delegated = set()
    for n in children:
        p = n.get('properties', {})
        if n.get('type') != 'button' or not isinstance(p.get('text'), str):
            continue
        label = by_id.get(p.get('textDelegate'))
        if label and label.get('properties', {}).get('text') == p['text']:
            delegated.add(label['id'])
        declarations.append({'literal': normal(p['text']), 'node_ids': [n['id']],
                             'box': rect(n, origin), 'control': True, 'kind': 'button'})
    for n in children:
        p = n.get('properties', {})
        if n.get('type') != 'text' or not isinstance(p.get('text'), str) or n['id'] in delegated:
            continue
        semantic = p.get('semantic_item')
        peers = [x for x in children if semantic and surface(x)
                 and x.get('properties', {}).get('semantic_item') == semantic]
        labels = [x for x in children if x.get('type') == 'text'
                  and x.get('properties', {}).get('semantic_item') == semantic]
        containing = [x for x in peers if inside(rect(n), rect(x))]
        # A shared row ID does NOT make a title/metric the follow-button label.
        picked = containing if len(containing) == 1 else peers if len(peers) == len(labels) == 1 else []
        if len(picked) == 1:
            declarations.append({'literal': normal(p['text']),
                'node_ids': [picked[0]['id'], n['id']], 'box': rect(picked[0], origin),
                'label_box': rect(n, origin), 'control': True, 'kind': 'surface_label'})
        else:
            declarations.append({'literal': normal(p['text']), 'node_ids': [n['id']],
                'box': rect(n, origin), 'control': False, 'kind': 'text'})
    return declarations


def source_footprint(ink, parent, evidence):
    """A fallible role hint ONLY; never return a target widget rectangle."""
    candidates = []
    for a in evidence.get('atoms', []):
        b = a.get('canvas_box')
        if (a.get('class') not in ('Compo', 'Button') or not isinstance(b, list) or len(b) != 4
                or any(not isinstance(v, (int, float)) or isinstance(v, bool) for v in b)):
            continue
        box = [b[0], b[1], b[2]-b[0], b[3]-b[1]]
        if (valid_box(box) and box[2] <= .75*parent['style']['width']
                and box[3] <= min(72, .6*parent['style']['height']) and inside(ink, box)):
            candidates.append(a['id'])
    return candidates[0] if len(candidates) == 1 else None


def validate_control_occurrences(children, parent, ocr, items, canvas, evidence,
                                 previous_audit=None, *, role_binding=None):
    origin = parent['style']['offset']; bounds = rect(parent)
    owned = evidence.get('supplemental_source_text', {}).get('owned_text_occurrences', [])
    pending = {}
    if previous_audit is not None:
        if previous_audit.get('schema') != CONTRACT or previous_audit.get('group') != parent['id']:
            raise RuntimeError('SOURCE_CONTROL_PREVIOUS_GROUP_MISMATCH')
        pending = {x['witness']: x for x in previous_audit['conflicts']}
        if role_binding is not None and previous_audit.get('role_binding_sha256') != role_binding['binding_sha256']:
            raise RuntimeError('SOURCE_CONTROL_PREVIOUS_ROLE_BINDING_CHANGED')
        if role_binding is None and previous_audit.get('role_binding_sha256'):
            raise RuntimeError('SOURCE_CONTROL_PREVIOUS_ROLE_BINDING_REMOVED')
    valid, abstentions = [], []
    for item in items:
        if not valid_box(item.get('box')) or not inside(item['box'], bounds):
            continue
        literal = normal(item.get('text', ''))
        siblings = [i for i in items if normal(i.get('text', '')) == literal
                    and valid_box(i.get('box')) and inside(i['box'], bounds)]
        matches = [m for m in occurrences(ocr, item.get('text', ''), canvas)
                   if inside(m['source_box'], bounds)]
        m = matches[0] if len(matches) == 1 else None
        owners = [a for a in owned if m and a['id'] == 'native_ocr::'+m['row_id']]
        if (item.get('confidence') != 'high' or item.get('role') in ('artwork', 'uncertain')
                or not 2 <= len(literal) <= 40 or '\n' in item.get('text', '')
                or len(siblings) != 1 or m is None
                or normal(m['recognized_line']) != literal
                or m['normalized_range'] != [0, len(literal)]
                or len(owners) != 1 or owners[0].get('owner_group') != parent['id']
                or any(a.get('id') == owners[0]['id'] for a in evidence.get(
                    'supplemental_source_text', {}).get('ambiguous_occurrences', []))
                or not colocated(item['box'], m['source_box'])):
            abstentions.append({'witness': item['id'], 'reason': 'no_unique_complete_agreeing_owned_source'})
            continue
        valid.append({'witness': item['id'], 'text': item['text'], 'source_occurrence': m,
                      'independent_source_box': deepcopy(item['box'])})
    by_witness = {v['witness']: v for v in valid}
    for identity, old in pending.items():
        current = by_witness.get(identity)
        if (current is None or current['text'] != old['text']
                or current['source_occurrence'] != old['source_occurrence']
                or current['independent_source_box'] != old['independent_source_box']):
            raise RuntimeError('SOURCE_CONTROL_PENDING_SOURCE_CHANGED')
    if role_binding is None:
        declared = declarations(children, origin)
    else:
        from uniui.source_control_roles import role_declarations
        declared = role_declarations(children, parent, role_binding)
    # A missing plain label is not enough. Establish >=2 separate correctly
    # located explicit controls from these same independent source observations.
    family = set()
    for v in valid:
        hits = [d for d in declared if d['literal'] == normal(v['text']) and d['control']
                and contains_center(v['source_occurrence']['source_box'], d['box'])]
        if len(hits) == 1:
            family.add(hits[0]['node_ids'][0])
    conflicts, resolved, checked = [], [], []
    for v in valid:
        hits = [d for d in declared if d['literal'] == normal(v['text'])]
        positioned = [d for d in hits if contains_center(v['source_occurrence']['source_box'], d['box'])
                      and ('label_box' not in d or colocated(v['source_occurrence']['source_box'], d['label_box']))]
        old = pending.get(v['witness'])
        if (len(hits) == len(positioned) == 1
                and (not old or old['kind'] != 'geometry' or hits[0]['control'] or hits[0].get('position_required'))):
            if old: resolved.append({**v, 'reason': 'one_source_bound_literal_owner',
                                     'surface_completeness_proven': False})
            checked.append({'witness': v['witness'], 'node_ids': hits[0]['node_ids']})
            continue
        if len(hits) == 1 and (hits[0]['control'] or hits[0].get('position_required')) and not positioned:
            ids = hits[0]['node_ids']
            if hits[0]['kind'] == 'surface_label' and contains_center(v['source_occurrence']['source_box'], hits[0]['box']):
                ids = ids[1:]  # The surface already contains the source; don't authorize its rewrite.
            conflicts.append({**v, 'kind': 'geometry', 'node_ids': ids,
                              'reason': 'labelled_control_not_at_its_unique_source_occurrence'})
        elif old or (len(family) >= 2 and source_footprint(v['source_occurrence']['source_box'], parent, evidence)
                     and (not hits or len(hits) > 1)):
            conflicts.append({**v, 'kind': 'ownership', 'node_ids': [n for d in hits for n in d['node_ids']],
                              'reason': 'missing_or_multiple_literal_owners_in_source_control_family'})
        else:
            abstentions.append({'witness': v['witness'], 'reason': 'no_unambiguous_control_conflict'})
    errors = []
    for c in conflicts:
        payload = {'schema': CONTRACT, 'group': parent['id'], 'literal': c['text'],
                   'source_box_canvas_xywh': c['source_occurrence']['source_box'],
                   'independent_source_box_canvas_xywh': c['independent_source_box'],
                   'source_ocr_confidence': c['source_occurrence']['confidence'],
                   'node_ids': c['node_ids'], 'kind': c['kind'],
                   'instruction': 'Recheck clean SOURCE pixels and this uniquely owned complete literal occurrence. '
                       'Reconcile its explicit text/control responsibility and position once; retain unrelated '
                       'leaves and all other labels. OCR boxes are approximate glyph ink, NOT button surfaces. '
                       'Do not copy an ink box as a control box, clamp detector hints, guess missing content, '
                       'shrink the parent, erase a label, or evade the conflict by changing semantic metadata. '
                       'Missing/multiple owners need the full envelope; an existing misplaced control can use '
                       'only its attributed geometry fields. Use the unchanged GROUP coordinate contract.'}
        prefix = 'SOURCE_CONTROL_GEOMETRY_CONFLICT:' if c['kind'] == 'geometry' else 'SOURCE_CONTROL_OMISSION_CONFLICT:'
        errors.append(prefix+json.dumps(payload, ensure_ascii=False))
    audit = {'schema': CONTRACT, 'group': parent['id'], 'conflicts': conflicts,
                   'resolved': resolved, 'checked': checked, 'abstentions': abstentions,
                   'verified_control_family_size': len(family),
                   'policy': 'Read-only source conflict gate; two fallible observations, complete row and unique '
                       'group ownership. OCR>=0.5 is corroborated, not human certainty. No geometry inference, '
                       'automatic insertion/deletion, output/score input, generic completeness claim or extra retries. '
                       'Control location uses ink center, not exact glyph containment; thin indicators/carets and '
                       'ambiguous shared-row semantic associations are not control surfaces.'}
    if role_binding is not None:
        audit.update(role_contract=role_binding['schema'], role_binding_sha256=role_binding['binding_sha256'],
                     role_declarations=declared,
                     role_policy='Frozen pre-fit raw containment, not post-fit inferred ownership. '
                        'A noncontaining semantic peer does not force its label into a surface; '
                        'the explicit label source position remains required. No changed source thresholds '
                        'or geometry/metadata erasure of pending responsibility.')
    return errors, audit
