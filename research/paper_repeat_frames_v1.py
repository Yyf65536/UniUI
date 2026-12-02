"""Align existing repeated containers to source-supported, closed frame tracks."""
from copy import deepcopy

import numpy as np

from paper_source_rectangles_v1 import observe
from viewport_v4.live import ocr_evidence
from viewport_v8.feedback_v5 import protected
from viewport_v8.source_layout import bind_tree

def frame_tracks(image, records, box, stroke):
    pixels = np.asarray(image.convert('RGB'))
    h, w = pixels.shape[:2]
    targets = []
    for r in records:
        x1,y1,x2,y2 = r['box']
        if r['flat_color_fraction'] > 0.25 or not (0 < x1 < x2 < w and 0 < y1 < y2 < h):
            continue
        frame = [x1-1,y1-1,x2+1,y2+1]
        if (frame[0] < box[0] or frame[1] < box[1] or frame[2] > box[2] or frame[3] > box[3]
                or x2-x1 < 0.7*(box[2]-box[0])):
            continue
        edges = (pixels[y1-1,x1:x2], pixels[y2,x1:x2], pixels[y1:y2,x1-1], pixels[y1:y2,x2])
        if all(np.mean(np.all(edge == stroke, axis=1)) >= 0.95 for edge in edges):
            targets.append(frame)
    return sorted(targets, key=lambda b: b[1])


def patch_cards(root, targets, group, evidence, geometry, records):
    kids = root.get('children', [])
    if len(kids) < 3 or len(kids) != len(targets):
        return False
    if any((b[0],b[2]) != (targets[0][0],targets[0][2]) for b in targets):
        return False
    if any(a[3] > b[1] for a,b in zip(targets,targets[1:])):
        return False
    binding,_ = bind_tree(root,evidence)
    owner = group['box']
    for child, target in zip(kids,targets):
        x1,y1,x2,y2 = target
        b = geometry[child['id']]
        anchors = [binding[n['id']]['source_box'] for n in child.get('children', []) if n['id'] in binding]
        if not anchors:
            # Descendant bindings can support a post with an unmatched header.
            from paper_layout_patch_v1 import nodes
            anchors = [binding[n['id']]['source_box'] for n in nodes(child) if n['id'] in binding]
        if not any(y1 <= (a[1]+a[3])/2 <= y2 for a in anchors):
            return False
        if abs(b[0]-x1) > 12 or abs(b[2]-x2) > 12 or abs((b[3]-b[1])-(y2-y1)) > 20:
            return False
    root['style'].update(paddingTop=targets[0][1]-owner[1], paddingLeft=targets[0][0]-owner[0],
                         paddingRight=owner[2]-targets[0][2], gap=0)
    end = targets[0][1]
    for child, target in zip(kids,targets):
        x1,y1,x2,y2 = target
        child['style'].update(width='100%',height=y2-y1,marginTop=y1-end,marginBottom=0)
        end = y2
        bands = [r for r in records if r['flat_color_fraction'] >= .82
                 and abs(r['box'][0]-x1) <= 3 and abs(r['box'][2]-x2) <= 3
                 and y1 < r['box'][1] < r['box'][3] < y2]
        if len(bands) != 2 or bands[0]['box'][3] != bands[1]['box'][1]:
            continue
        head = child['children'][0]
        old_box = geometry[head['id']]
        header = bands[0]['box']
        if (head['kind'] in ('row','column') and
                abs(old_box[0]-header[0]) <= 8 and abs(old_box[2]-header[2]) <= 8 and
                abs(old_box[1]-geometry[child['id']][1]) <= 4 and
                abs((old_box[3]-old_box[1])-(header[3]-header[1])) <= 4):
            head['style']['backgroundColor'] = bands[0]['color']
            child['style']['backgroundColor'] = bands[1]['color']
    return True


def repair(local, entry, image, diagnostics):
    out = deepcopy(local)
    groups = {g['id']:g for g in entry['preflight']['groups']}
    records = observe(image)
    geometry = {n['id']:n['box'] for n in diagnostics['dslGeometry']}
    evidence = ocr_evidence(entry)
    changes = []
    for item in out['locals']:
        root = item['root']
        gid = item['group_id']
        kids = root.get('children', [])
        style = root['style']
        if (root['kind'] != 'column' or len(kids) < 3 or style.get('borderWidth',0) or
                style.get('justifyContent','flex-start') != 'flex-start' or
                any(c['kind'] != 'column' or c['style'].get('borderWidth') != 1
                    or c['style'].get('flex',0) or c['style'].get('marginLeft',0)
                    or c['style'].get('marginRight',0) for c in kids)):
            continue
        stroke = {c['style'].get('borderColor') for c in kids}
        if len(stroke) != 1 or None in stroke:
            continue
        color = tuple(bytes.fromhex(stroke.pop()[1:]))
        targets = frame_tracks(image, records, groups[gid]['box'], color)
        if patch_cards(root,targets,groups[gid],evidence[gid],geometry,records):
            changes.append(dict(group=gid, source_frames=targets, children=[c['id'] for c in kids]))
    assert protected(local) == protected(out)
    return out, changes
