"""Fit intact column tracks to source text and a fixed ownership frame."""
from copy import deepcopy

from viewport_v4.common import read
from viewport_v4.live import ocr_evidence
from viewport_v8.source_layout import bind_tree, union
from viewport_v8.source_row_tracks_v2 import project_lefts


def source_rows(entry):
    """Supplement core matches with OCR wholly within one reviewed ownership box."""
    rows = ocr_evidence(entry)
    assigned = {r['source_ocr_id'] for group in rows.values() for r in group}
    sx, sy = entry['receipt']['transform']['scale_xy']
    for t in read(entry['review']['ocr_path'])['texts']:
        if t['id'] in assigned:
            continue
        box = [t['column_min']*sx, t['row_min']*sy, t['column_max']*sx, t['row_max']*sy]
        owners = [g['id'] for g in entry['preflight']['groups']
                  if all(g['box'][i] <= box[i] and box[i+2] <= g['box'][i+2] for i in (0,1))]
        if len(owners)==1:
            rows[owners[0]].append(dict(text=t['content'],source_ocr_id=t['id'],canonical_box=box))
    return rows


def rendered_text(node, fragments):
    return fragments.get(node['id'], []) + [box for child in node.get('children', [])
                                             for box in rendered_text(child, fragments)]


def propose(parent, owner, bindings, fragments, geometry):
    kids = parent.get('children', [])
    style = parent['style']
    if (parent['kind'] != 'column' or len(kids) < 3
            or style.get('justifyContent','flex-start') != 'flex-start'
            or style.get('flexWrap','nowrap') != 'nowrap'
            or any(c['id'] not in bindings or c['style'].get('flex',0) for c in kids)):
        return None
    before = [geometry[c['id']] for c in kids]
    if before[-1][3] <= owner[3]+1:
        return None
    source = [bindings[c['id']] for c in kids]
    ids = [i for row in source for i in row['source_ocr_ids']]
    spans = [row['source_box'] for row in source]
    if (len(ids)!=len(set(ids)) or
            any(a[3]>b[1]+2 for a,b in zip(spans,spans[1:]))):
        return None
    measured = [rendered_text(child,fragments) for child in kids]
    if any(not lines for lines in measured):
        return None
    rendered = [union(lines) for lines in measured]
    desired = [box[1]+(src[1]+src[3]-actual[1]-actual[3])/2
               for box,src,actual in zip(before,spans,rendered)]
    border = style.get('borderWidth',0)
    box=geometry[parent['id']]
    start=box[1]+border+style.get('paddingTop',style.get('padding',0))
    end=min(box[3],owner[3])-border-style.get('paddingBottom',style.get('padding',0))
    heights=[b[3]-b[1] for b in before]
    positions=project_lefts(desired,heights,start,end)
    if positions is None:
        return None
    previous=start
    gaps=[]
    for y,h in zip(positions,heights):
        gap=max(0,round((y-previous)*64)/64)
        gaps.append(gap)
        previous+=gap+h
    if previous>end+1/64:
        return None
    return dict(node=parent['id'], child_ids=[c['id'] for c in kids], margins_top=gaps,
                expected_tops=positions, heights=heights, source_anchors=source)


def repair(local, entry, diagnostics):
    evidence=source_rows(entry)
    geometry={r['id']:r['box'] for r in diagnostics['dslGeometry']}
    owners={g['id']:g['box'] for g in entry['preflight']['groups']}
    fragments={}
    for f in diagnostics['dslTextFragments']:
        fragments.setdefault(f['id'],[]).extend(f['lineBoxes'])
    revised=deepcopy(local)
    changes=[]
    for item in revised['locals']:
        group=item['group_id']
        root=item['root']
        bindings,_=bind_tree(root,evidence[group])
        def walk(parent):
            patch=propose(parent,owners[group],bindings,fragments,geometry)
            if patch:
                parent['style']['gap']=0
                for child,margin in zip(parent['children'],patch['margins_top']):
                    child['style'].update(marginTop=margin,marginBottom=0)
                changes.append(dict(group=group,**patch))
                return
            for child in parent.get('children',[]):
                walk(child)
        walk(root)
    return revised,changes
