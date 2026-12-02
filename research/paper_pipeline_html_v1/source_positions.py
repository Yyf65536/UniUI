"""Source-position feedback for fixed-size HTML controls and repeated rows."""
from copy import deepcopy
from statistics import median

from viewport_v4.live import ocr_evidence
from viewport_v8.feedback_v5 import protected
from viewport_v8.source_layout import bind_tree, union
from viewport_v8.source_row_tracks_v2 import project_lefts

MIN_DISPLACEMENT = 12
ROUNDING = 64


def center(box, axis):
    return (box[axis] + box[axis + 2]) / 2


def leaves(node):
    if node['kind'] == 'text':
        yield node['id']
    for child in node.get('children', []):
        yield from leaves(child)


def update(node, fields):
    style = node['style']
    changes = []
    for field, value in fields.items():
        if style.get(field) != value:
            changes.append(dict(node=node['id'], field=field, before=style.get(field), after=value))
            style[field] = value
    return changes


def move_button(root, group, geometry, bindings, fragments):
    children = root.get('children', [])
    if len(children) != 1 or children[0]['kind'] != 'button' or root['kind'] not in ('row', 'column'):
        return None
    child = children[0]
    if any(child['style'].get(k, 0) for k in ('flex', 'marginTop', 'marginRight',
                                             'marginBottom', 'marginLeft', 'alignSelf')):
        return None
    if any(isinstance(child['style'].get(k), str) for k in ('width', 'minWidth', 'maxWidth')):
        return None
    text_ids = list(leaves(child))
    if len(text_ids) != 1 or text_ids[0] not in bindings or len(fragments.get(text_ids[0], [])) != 1:
        return None
    ident = text_ids[0]
    source_label = bindings[ident]['source_box']
    rendered_label = fragments[ident][0]
    frame, actual, source = geometry[root['id']], geometry[child['id']], group['core_box']
    if any(source[i] > source_label[i] or source[i+2] < source_label[i+2] for i in (0, 1)):
        return None
    size = [actual[i+2]-actual[i] for i in (0, 1)]
    if any(not 0.8 <= size[i]/(source[i+2]-source[i]) <= 1.2 for i in (0, 1)):
        return None
    target = [center(source, i)-size[i]/2 for i in (0, 1)]
    delta = [target[i]-actual[i] for i in (0, 1)]
    if max(map(abs, delta)) < 2 * MIN_DISPLACEMENT:
        return None
    error = [center(source_label, i)-center(rendered_label, i) for i in (0, 1)]
    if any(abs(error[i]-delta[i]) > max(8, abs(error[i])) for i in (0, 1)):
        return None
    border = root['style'].get('borderWidth', 0)
    padding = [target[i]-frame[i]-border for i in (0, 1)]
    trailing = [frame[i+2]-border-target[i]-size[i] for i in (0, 1)]
    if min(*padding, *trailing) < 0:
        return None
    fields = dict(justifyContent='flex-start', alignItems='flex-start',
                  paddingLeft=padding[0], paddingTop=padding[1],
                  paddingRight=trailing[0], paddingBottom=trailing[1])
    return dict(rule='single_control_position', source_ocr_ids=bindings[ident]['source_ocr_ids'],
                source=source, previous=actual, expected_origin=target,
                measured_tracks={child['id']: actual},
                changes=update(root, fields))


def move_rows(root, group, geometry, bindings, fragments):
    kids = root.get('children', [])
    style = root['style']
    if (root['kind'] != 'column' or len(kids) < 3 or
            style.get('justifyContent', 'flex-start') != 'flex-start' or
            style.get('flexWrap', 'nowrap') != 'nowrap' or
            any(c['kind'] not in ('row', 'column') or c['style'].get('flex', 0) for c in kids)):
        return None
    frame = geometry[root['id']]
    boxes = [geometry[c['id']] for c in kids]
    width = frame[2]-frame[0]
    if any(b[2]-b[0] < 0.75*width or abs(b[0]-boxes[0][0]) > 4 for b in boxes):
        return None

    used = set()
    rows = []
    for box, child in zip(boxes, kids):
        keys = [key for key in leaves(child) if key in bindings and fragments.get(key)]
        anchors = [bindings[key] for key in keys]
        source_ids = [i for binding in anchors for i in binding['source_ocr_ids']]
        if not source_ids or used.intersection(source_ids) or len(set(source_ids)) != len(source_ids):
            return None
        used.update(source_ids)
        boxes_source = [item['source_box'] for item in anchors]
        shift = [center(item, 1)-center(union(fragments[key]), 1)
                 for item, key in zip(boxes_source, keys)]
        # Exact OCR anchors inside an unchanged track can disagree vertically by
        # about one glyph height when its typography differs from the source.
        tolerance = max(MIN_DISPLACEMENT, min(20, median(b[3]-b[1] for b in boxes_source)))
        if max(shift)-min(shift) > tolerance + 1/ROUNDING:
            return None
        rows.append(dict(source=union(boxes_source), source_ocr_ids=source_ids,
                         desired_top=box[1]+median(shift), measured_top=box[1]))
    if any(a['source'][3] > b['source'][1] for a, b in zip(rows, rows[1:])):
        return None
    border = style.get('borderWidth', 0)
    lo = max(frame[1]+border+style.get('paddingTop', style.get('padding', 0)), group['box'][1])
    hi = min(frame[3]-border-style.get('paddingBottom', style.get('padding', 0)), group['box'][3])
    heights = [box[3]-box[1] for box in boxes]
    desired = [row['desired_top'] for row in rows]
    tops = project_lefts(desired, heights, lo, hi)
    if tops is None:
        return None
    before = sum(abs(row['measured_top']-want) for row, want in zip(rows, desired))
    after = sum(abs(top-want) for top, want in zip(tops, desired))
    if before-after < MIN_DISPLACEMENT * len(rows):
        return None

    changes = update(root, {'gap': 0})
    end = lo
    for top, height, child in zip(tops, heights, kids):
        margin = round(max(0, top-end)*ROUNDING)/ROUNDING
        changes.extend(update(child, {'marginTop': margin, 'marginBottom': 0}))
        end += margin+height
    return dict(rule='repeated_vertical_rows', source_support=rows, expected_tops=tops,
                measured_tracks={child['id']: box for child, box in zip(kids, boxes)},
                changes=changes)


def repair(local, entry, diagnostics):
    revised = deepcopy(local)
    geometry = {row['id']: row['box'] for row in diagnostics['dslGeometry']}
    fragments = {}
    for row in diagnostics['dslTextFragments']:
        fragments.setdefault(row['id'], []).extend(row['lineBoxes'])
    evidence = ocr_evidence(entry)
    groups = {group['id']: group for group in entry['preflight']['groups']}
    changes = []
    for item in revised['locals']:
        root = item['root']
        gid = item['group_id']
        bindings, _ = bind_tree(root, evidence[gid])
        for rule in (move_button, move_rows):
            proof = rule(root, groups[gid], geometry, bindings, fragments)
            if proof and proof['changes']:
                changes.append(dict(group=gid, **proof))
    assert protected(revised) == protected(local), 'POSITION_FEEDBACK_CHANGED_CONTENT_OR_LEAF_STYLE'
    return revised, changes
