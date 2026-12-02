"""Place uniquely observed flat surfaces inside existing singleton DSL owners."""
from copy import deepcopy

from paper_source_flow_v1 import width


def repair(local, entry, diagnostics, rectangles):
    revised = deepcopy(local)
    boxes = {row['id']: row['box'] for row in diagnostics['dslGeometry']}
    frames = {g['id']: g['box'] for g in entry['preflight']['groups']}
    proofs = []
    for group in revised['locals']:
        root, gid = group['root'], group['group_id']
        kids = root.get('children', [])
        if root['kind'] not in ('row', 'column') or len(kids) != 1 or kids[0]['kind'] not in ('separator', 'button'):
            continue
        child = kids[0]
        style, outer = child['style'], root['style']
        color = style.get('backgroundColor') or outer.get('backgroundColor')
        if not color or any(style.get(k, 0) for k in ('marginTop', 'marginLeft', 'marginRight', 'marginBottom', 'flex', 'alignSelf')):
            continue
        parent, frame = boxes[root['id']], frames[gid]
        if outer.get('borderWidth', 0) or style.get('borderWidth', 0):
            continue
        candidates = []
        for rect in rectangles:
            b = rect['box']
            clipped = [max(b[0], frame[0]), max(b[1], frame[1]), min(b[2], frame[2]), min(b[3], frame[3])]
            area = max(0, width(clipped)) * max(0, clipped[3]-clipped[1])
            if (rect['color'] == color.casefold() and rect['flat_color_fraction'] >= .8
                    and width(b) >= 4*(b[3]-b[1]) and width(b) >= .4*width(frame)
                    and area >= .5*width(b)*(b[3]-b[1])
                    and all(parent[i] <= clipped[i] and clipped[i+2] <= parent[i+2] for i in (0, 1))):
                candidates.append(clipped)
        if len(candidates) != 1:
            continue
        target = candidates[0]
        if (max(abs(a-b) for a, b in zip(boxes[child['id']], target, strict=True)) < 1
                and outer.get('backgroundColor') != color):
            continue
        if outer.get('backgroundColor') == color:
            del outer['backgroundColor']
        outer.update(alignItems='flex-start', justifyContent='flex-start', paddingLeft=target[0]-parent[0],
                     paddingTop=target[1]-parent[1], paddingRight=0, paddingBottom=0)
        style.update(width=width(target), height=target[3]-target[1], backgroundColor=color)
        proofs.append(dict(group=gid, node=child['id'], target=target, color=color,
                           before=boxes[child['id']], content_tree_preserved=True))
    return revised, proofs
