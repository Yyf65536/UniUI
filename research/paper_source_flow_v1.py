"""Source-bound geometry feedback for intact DSL tracks and exact OCR lines."""
from copy import deepcopy
from statistics import median

from paper_source_column_fit_v1 import source_rows
from viewport_v8.source_layout import bind_tree, union
from viewport_v8.source_row_tracks_v2 import project_lefts


def nodes(root):
    yield root
    for child in root.get('children', []):
        yield from nodes(child)


def fragments(diagnostics):
    result = {}
    for row in diagnostics['dslTextFragments']:
        result.setdefault(row['id'], []).extend(row['lineBoxes'])
    return {key: sorted(lines, key=lambda b: (b[1], b[0])) for key, lines in result.items()}


def center_y(box):
    return (box[1] + box[3]) / 2


def width(box):
    return box[2] - box[0]


def vertical(local, entry, diagnostics):
    revised = deepcopy(local)
    evidence = source_rows(entry)
    frames = {g['id']: g['box'] for g in entry['preflight']['groups']}
    boxes = {row['id']: row['box'] for row in diagnostics['dslGeometry']}
    lines = fragments(diagnostics)
    proofs = []
    for item in revised['locals']:
        gid, root = item['group_id'], item['root']
        binding, ambiguous = bind_tree(root, evidence[gid])

        def walk(parent):
            kids = parent.get('children', [])
            style = parent['style']
            if (parent['kind'] == 'column' and len(kids) >= 3
                    and style.get('justifyContent', 'flex-start') == 'flex-start'
                    and style.get('flexWrap', 'nowrap') == 'nowrap'
                    and all(not child['style'].get('flex', 0) for child in kids)):
                proof = fit_column(parent, kids, frames[gid], binding, ambiguous, boxes, lines)
                if proof:
                    proofs.append(dict(group=gid, **proof))
                    return
            for child in kids:
                walk(child)

        walk(root)
    return revised, proofs


def fit_column(parent, kids, frame, binding, ambiguous, boxes, lines):
    style = parent['style']
    prior = [boxes[child['id']] for child in kids]
    heights = [box[3] - box[1] for box in prior]
    before = [box[1] for box in prior]
    desired = list(before)
    anchors, spans, source_ids = {}, [], []
    for i, child in enumerate(kids):
        keys = [n['id'] for n in nodes(child) if n['kind'] == 'text' and n['id'] in binding
                and n['id'] not in ambiguous and lines.get(n['id'])]
        if keys:
            anchors.update((key, binding[key]['source_box']) for key in keys)
            source_ids.extend(j for key in keys for j in binding[key]['source_ocr_ids'])
            spans.append(union([anchors[key] for key in keys]))
            desired[i] += median(center_y(anchors[key]) - center_y(union(lines[key])) for key in keys)
    if (len(spans) < 3 or len(source_ids) != len(set(source_ids))
            or any(a[3] > b[1] + 2 for a, b in zip(spans, spans[1:]))):
        return None
    parent_box = boxes[parent['id']]
    border = style.get('borderWidth', 0)
    start = parent_box[1] + border + style.get('paddingTop', style.get('padding', 0))
    bottom = min(frame[3], parent_box[3]) if 'height' in style else frame[3]
    end = bottom - border - style.get('paddingBottom', style.get('padding', 0))
    tops = project_lefts(desired, heights, start, end)
    if tops is None:
        return None
    improvement = sum(abs(a-b) - abs(c-b) for a, b, c in zip(before, desired, tops, strict=True))
    if improvement < 2 * len(spans) and not (prior[-1][3] > end + 1 and improvement > 0):
        return None
    style['gap'] = 0
    cursor = start
    for child, top, height in zip(kids, tops, heights, strict=True):
        margin = round(max(0, top - cursor) * 64) / 64
        child['style'].update(marginTop=margin, marginBottom=0)
        cursor += margin + height
    return dict(node=parent['id'], anchors=anchors, before=before, desired=desired,
                projected=tops, child_heights={c['id']: h for c, h in zip(kids, heights, strict=True)})


def typography(local, entry, diagnostics):
    revised = deepcopy(local)
    evidence = source_rows(entry)
    lines = fragments(diagnostics)
    proofs = []
    for item in revised['locals']:
        gid, root = item['group_id'], item['root']
        bound, ambiguous = bind_tree(root, evidence[gid])
        source = {row['source_ocr_id']: row['canonical_box'] for row in evidence[gid]}
        for node in nodes(root):
            key, style = node['id'], node['style']
            if node['kind'] != 'text' or key not in bound or key in ambiguous or not lines.get(key):
                continue
            actual = lines[key]
            target = sorted([source[k] for k in bound[key]['source_ocr_ids']], key=lambda b: (b[1], b[0]))
            if (len(actual) != len(target) or any(min(width(a), width(b)) < 24 for a, b in zip(actual, target))
                    or any(a[3] > b[1] + 2 for a, b in zip(target, target[1:]))):
                continue
            ratios = [width(b) / width(a) for a, b in zip(actual, target, strict=True)]
            scale = median(ratios)
            old = style['fontSize']
            size = round(old * scale * 4) / 4
            if (not .8 <= scale <= 1.25 or abs(scale - 1) < .05 or max(ratios)-min(ratios) > .12
                    or abs(size-old) < .5 or size > style['lineHeight']):
                continue
            style['fontSize'] = size
            proofs.append(dict(group=gid, node=key, old=old, new=size, target=target))
    return revised, proofs


def separators(local, entry, diagnostics, rectangles):
    revised = deepcopy(local)
    boxes = {row['id']: row['box'] for row in diagnostics['dslGeometry']}
    frames = {g['id']: g['box'] for g in entry['preflight']['groups']}
    proofs = []
    for item in revised['locals']:
        gid, root = item['group_id'], item['root']
        kids = root.get('children', [])
        if root['kind'] not in ('row', 'column') or len(kids) != 1 or kids[0]['kind'] != 'separator':
            continue
        child = kids[0]
        a, frame = boxes[child['id']], frames[gid]
        s, rs = child['style'], root['style']
        if (width(a) < 4 * (a[3]-a[1]) or rs.get('borderWidth', 0)
                or any(s.get(k, 0) for k in ('marginLeft', 'marginTop', 'alignSelf', 'flex'))):
            continue
        color = s.get('backgroundColor', '').casefold()
        matches = []
        for rect in rectangles:
            b = rect['box']
            if (rect['color'] == color and rect['flat_color_fraction'] >= .95
                    and max(abs(a[0]-b[0]), abs(a[2]-b[2])) <= 4
                    and min(b[3], frame[3])-max(b[1], frame[1]) >= (b[3]-b[1])/2):
                matches.append([max(b[0], frame[0]), max(b[1], frame[1]),
                                min(b[2], frame[2]), min(b[3], frame[3])])
        if len(matches) != 1 or max(abs(x-y) for x, y in zip(a, matches[0], strict=True)) < 4:
            continue
        target = matches[0]
        parent = boxes[root['id']]
        if any(target[i] < parent[i] or target[i+2] > parent[i+2] for i in (0, 1)):
            continue
        rs.update(alignItems='flex-start', justifyContent='flex-start', paddingLeft=target[0]-parent[0],
                  paddingTop=target[1]-parent[1], paddingRight=0, paddingBottom=0)
        s.update(width=width(target), height=target[3]-target[1])
        proofs.append(dict(group=gid, node=child['id'], before=a, target=target))
    return revised, proofs
