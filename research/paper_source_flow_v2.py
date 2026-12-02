"""Capacity-aware source typography and single-control surface alignment."""
from copy import deepcopy

from paper_source_flow_v1 import fragments, nodes, typography as propose_typography, width


def typography(local, entry, diagnostics):
    revised, proposed = propose_typography(local, entry, diagnostics)
    original = {n['id']: n for group in local['locals'] for n in nodes(group['root'])}
    target = {n['id']: n for group in revised['locals'] for n in nodes(group['root'])}
    boxes = {n['id']: n['box'] for n in diagnostics['dslGeometry']}
    lines = fragments(diagnostics)
    accepted = []
    for proof in proposed:
        key = proof['node']
        style = original[key]['style']
        border = style.get('borderWidth', 0)
        capacity = (width(boxes[key]) - 2*border - style.get('paddingLeft', style.get('padding', 0))
                    - style.get('paddingRight', style.get('padding', 0)))
        projected = max(width(line) for line in lines[key]) * proof['new']/proof['old']
        if projected + 2 > capacity:
            target[key]['style']['fontSize'] = proof['old']
        else:
            accepted.append(dict(proof, available_width=capacity, predicted_max_width=projected))
    return revised, accepted


def controls(local, entry, diagnostics, rectangles):
    revised = deepcopy(local)
    boxes = {n['id']: n['box'] for n in diagnostics['dslGeometry']}
    frames = {g['id']: g['box'] for g in entry['preflight']['groups']}
    proofs = []
    for group in revised['locals']:
        root, gid = group['root'], group['group_id']
        children = root.get('children', [])
        if root['kind'] not in ('row', 'column') or len(children) != 1 or children[0]['kind'] != 'button':
            continue
        child = children[0]
        style, parent_style = child['style'], root['style']
        if any(style.get(k, 0) for k in ('marginLeft', 'marginTop', 'marginRight', 'marginBottom', 'flex', 'alignSelf')):
            continue
        box, parent, frame = boxes[child['id']], boxes[root['id']], frames[gid]
        if style.get('borderWidth', 0) or parent_style.get('borderWidth', 0):
            continue
        matches = [r['box'] for r in rectangles
                   if r['color'] == style.get('backgroundColor', '').casefold()
                   and r['flat_color_fraction'] >= .8
                   and all(abs((r['box'][i+2]-r['box'][i])-(box[i+2]-box[i])) <= 1 for i in (0, 1))
                   and all(max(frame[i], parent[i]) <= r['box'][i]
                           and r['box'][i+2] <= min(frame[i+2], parent[i+2]) for i in (0, 1))]
        if len(matches) != 1:
            continue
        target = matches[0]
        if max(abs(a-b) for a, b in zip(box, target, strict=True)) < 1:
            continue
        parent_style.update(alignItems='flex-start', justifyContent='flex-start',
                            paddingLeft=target[0]-parent[0], paddingTop=target[1]-parent[1],
                            paddingRight=0, paddingBottom=0)
        expected = [target[0], target[1], target[0]+width(box), target[1]+box[3]-box[1]]
        proofs.append(dict(group=gid, node=child['id'], before=box, target=expected, source_surface=target))
    return revised, proofs
