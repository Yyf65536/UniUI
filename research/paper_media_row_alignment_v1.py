"""Align an existing product/media row to uniquely matched source footprints."""
from copy import deepcopy
from statistics import median

from paper_source_rectangles_v1 import observe


def repair(local,entry,image,diagnostics):
    out=deepcopy(local)
    measured={n['id']:n['box'] for n in diagnostics['dslGeometry']}
    groups={g['id']:g['box'] for g in entry['preflight']['groups']}
    source=observe(image)
    changes=[]
    for group in out['locals']:
        root=group['root']
        if root['kind']!='column':
            continue
        for row in root.get('children',[]):
            kids=row.get('children',[])
            style=row['style']
            if (row['kind']!='row' or len(kids)<3 or style.get('flexWrap','nowrap')!='nowrap'
                or style.get('justifyContent','flex-start')!='flex-start'
                or any(c['kind']!='column' or not c.get('children') for c in kids)):
                continue
            artwork=[c['children'][0] for c in kids]
            colors={n['style'].get('backgroundColor') for n in artwork}
            if any(n['kind']!='separator' for n in artwork) or len(colors)!=1 or None in colors:
                continue
            color=next(iter(colors)).casefold()
            boxes=[measured[n['id']] for n in artwork]
            b=groups[group['group_id']]
            width=median(x[2]-x[0] for x in boxes);height=median(x[3]-x[1] for x in boxes)
            options=[r['box'] for r in source if r['color']==color and r['flat_color_fraction']>=.95
                     and abs(r['box'][2]-r['box'][0]-width)<=2 and abs(r['box'][3]-r['box'][1]-height)<=2
                     and all(b[i]<=r['box'][i] and r['box'][i+2]<=b[i+2] for i in (0,1))]
            if len(options)!=len(artwork) or len({x[1] for x in options})!=1:
                continue
            options.sort()
            dx=[r[0]-a[0] for a,r in zip(boxes,options)];dy=[r[1]-a[1] for a,r in zip(boxes,options)]
            shift_x,shift_y=median(dx),median(dy)
            if (max(dx)-min(dx)>3 or max(dy)-min(dy)>2 or max(abs(shift_x),abs(shift_y))<8
                or shift_x<0 or shift_y<0):
                continue
            children_end=max(measured[c['id']][2] for c in kids)
            row_box=measured[row['id']]
            if children_end+shift_x>b[2] or row_box[3]+shift_y>b[3]:
                continue
            style['marginLeft']=style.get('marginLeft',0)+shift_x
            style['marginTop']=style.get('marginTop',0)+shift_y
            changes.append(dict(group=group['group_id'],node=row['id'],media=[n['id'] for n in artwork],
                                source_boxes=options,shift_xy=[shift_x,shift_y]))
    return out,changes
