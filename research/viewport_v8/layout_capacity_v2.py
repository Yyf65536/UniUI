"""Source-bound explanations for measured capacity conflicts, no DSL edits.

Line counts are OCR/render observations, not a font estimator or proof that
every permissible layout is infeasible. Original gates remain authoritative.
"""
from .layout_capacity_v1 import diagnose as measured_capacity
from .source_context_binding_v1 import bind_tree
from .source_layout import union


def line_count(boxes):
    lines = []
    for box in sorted(boxes, key=lambda b: (b[1], b[0])):
        overlap = [i for i, b in enumerate(lines)
                   if min(box[3], b[3])-max(box[1], b[1]) >= .5*min(box[3]-box[1], b[3]-b[1])]
        if len(overlap) > 1: return None
        if overlap: lines[overlap[0]] = union([lines[overlap[0]], box])
        else: lines.append(box)
    return len(lines)


def diagnose(local, rendered, gate, evidence):
    result = measured_capacity(local, rendered, gate)
    geo = {n['id']: n for n in rendered['diagnostics']['dslGeometry']}
    fragments = {}
    for f in rendered['diagnostics']['dslTextFragments']:
        fragments.setdefault(f['id'], []).extend(f['lineBoxes'])
    indexed = {}; supports = {}; ocr = {}
    def walk(node):
        indexed[node['id']] = node
        for child in node.get('children', []): walk(child)
    for group in local['locals']:
        gid = group['group_id']; walk(group['root'])
        supports[gid], _ = bind_tree(group['root'], evidence.get(gid, []))
        ocr[gid] = {e['source_ocr_id']: e for e in evidence.get(gid, [])}
    def leaves(node):
        return ([node] if node['kind'] == 'text' else []) + [t for c in node.get('children', []) for t in leaves(c)]
    for conflict in result['conflicts']:
        gid = conflict['group']; details = []; missing = []
        for node in leaves(indexed[conflict['node']]):
            nid = node['id']; support = supports[gid].get(nid)
            if support is None or not fragments.get(nid) or nid not in geo:
                missing.append(nid); continue
            source = [ocr[gid][i]['canonical_box'] for i in support['source_ocr_ids']]
            actual = fragments[nid]; sb = union(source); ab = union(actual)
            sc, ac = line_count(source), line_count(actual)
            details.append({'node': nid, 'text': node['text'], 'source_support': support,
                'source_observed_lines': sc, 'rendered_observed_lines': ac,
                'extra_rendered_lines': None if sc is None or ac is None else ac-sc,
                'source_box': sb, 'rendered_glyph_box': ab, 'rendered_node_box': geo[nid]['box'],
                'source_glyph_width': sb[2]-sb[0], 'rendered_glyph_height': ab[3]-ab[1],
                'requested_font_size': node['style'].get('fontSize'),
                'requested_line_height': node['style'].get('lineHeight'),
                'rendered_font_size': geo[nid].get('css', {}).get('fontSize'),
                'rendered_line_height': geo[nid].get('css', {}).get('lineHeight'),
                'center_error_y': (ab[1]+ab[3]-sb[1]-sb[3])/2})
        conflict['source_text_diagnostics'] = details
        conflict['unbound_text_nodes'] = missing
        conflict['extra_line_nodes'] = [x['node'] for x in details if (x['extra_rendered_lines'] or 0) > 0]
        conflict['next_action'] = ('Inspect initial typography and width allocation before changing vertical spacing; preserve content and font size. '
            'Recorded line differences alone do not identify a model, compiler or font-family cause.' if conflict['extra_line_nodes'] else
            'Inspect parent spacing and fixed child footprints; no automatic geometry pass or layout change.')
    result.update(diagnostic_version=2, source_bindings_used=True, generated_coordinates_used_for_matching=False,
                  font_size_changed=False, content_changed=False, geometry_acceptance_changed=False)
    return result
