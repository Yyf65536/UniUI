"""Position a row of existing flat-color nodes using uniquely matched source boxes."""
from copy import deepcopy

from paper_source_rectangles_v1 import observe
from viewport_v8.feedback_v5 import protected


def match(node, geometry, records, owner):
    box = geometry[node['id']]
    width, height = box[2]-box[0], box[3]-box[1]
    color = node['style'].get('backgroundColor', '').casefold()
    if width < 24 or height < 14 or not color:
        return None
    candidates = []
    for record in records:
        x1,y1,x2,y2 = record['box']
        if (record['color'] == color and record['flat_color_fraction'] >= .9
                and owner[0] <= x1 < x2 <= owner[2] and owner[1] <= y1 < y2 <= owner[3]
                and abs(x2-x1-width) <= 2 and abs(y2-y1-height) <= 2):
            candidates.append(record['box'])
    return candidates[0] if len(candidates)==1 else None


def repair(local, entry, image, diagnostics):
    result=deepcopy(local)
    geometry={n['id']:n['box'] for n in diagnostics['dslGeometry']}
    groups={g['id']:g['box'] for g in entry['preflight']['groups']}
    records=observe(image)
    changes=[]
    for item in result['locals']:
        root=item['root']
        children=root.get('children', [])
        style=root['style']
        if (root['kind']!='row' or len(children)<2 or style.get('borderWidth',0)
                or style.get('flexWrap','nowrap')!='nowrap'
                or any(c['style'].get(k,0) for c in children for k in
                       ('flex','alignSelf','marginTop','marginBottom','marginRight'))):
            continue
        owner=groups[item['group_id']]
        targets=[match(child,geometry,records,owner) for child in children]
        if any(target is None for target in targets):
            continue
        if len({box[1] for box in targets}) != 1 or any(a[2]>b[0] for a,b in zip(targets,targets[1:])):
            continue
        if max(abs(geometry[c['id']][0]-target[0]) for c,target in zip(children,targets)) <= 2:
            continue
        # Only the container may change outside margins. Keep leaf paint,
        # geometry and content intact and solve the shared gap around it.
        retained=[0 if c.get('children') else c['style'].get('marginLeft',0) for c in children]
        gap=[b[0]-a[2]-retained[i] for i,(a,b) in enumerate(zip(targets,targets[1:]),1)]
        lead=targets[0][0]-owner[0]-retained[0]
        if lead < 0 or min(gap)<0 or len(set(gap))!=1:
            continue
        style.update(paddingLeft=lead,paddingRight=owner[2]-targets[-1][2],
                     paddingTop=targets[0][1]-owner[1],gap=gap[0],
                     justifyContent='flex-start',alignItems='flex-start')
        for child in children:
            if child.get('children'):
                child['style'].pop('marginLeft',None)
        changes.append(dict(group=item['group_id'],source_boxes=targets,
                            children=[c['id'] for c in children]))
    assert protected(local)==protected(result)
    return result,changes
