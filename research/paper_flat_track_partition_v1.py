"""Recover a misplaced linear artwork track with exact source rectangle evidence."""
from copy import deepcopy
from itertools import takewhile

from paper_source_rectangles_v1 import observe


def repair(local, entry, image, diagnostics):
    result=deepcopy(local)
    geometry={r['id']:r['box'] for r in diagnostics['dslGeometry']}
    group_boxes={g['id']:g['box'] for g in entry['preflight']['groups']}
    evidence=observe(image)
    changes=[]
    for item in result['locals']:
        root=item['root'];children=root.get('children',[]);style=root['style']
        if (root['kind']!='column' or style.get('borderWidth',0) or style.get('gap',0)
                or style.get('justifyContent','flex-start')!='flex-start'
                or any(style.get(k,0) for k in ('padding','paddingLeft','paddingTop'))):
            continue
        track=list(takewhile(lambda n:n['kind'] in ('icon','separator'),children))
        if len(track)<3 or len(track)==len(children):
            continue
        dimensions={(n['style'].get('width'),n['style'].get('height')) for n in track}
        colors={n['style'].get('backgroundColor',n['style'].get('color')) for n in track}
        if len(dimensions)!=1 or len(colors)!=1 or None in colors:
            continue
        w,h=next(iter(dimensions));color=next(iter(colors))
        if type(w) not in (int,float) or type(h) not in (int,float):
            continue
        old=[geometry[n['id']] for n in track]
        b=group_boxes[item['group_id']]
        if (old[-1][3]<=b[3]+1 or
                any(abs(a[0]-old[0][0])>max(8,w/2) for a in old)):
            continue
        matches=[]
        for r in evidence:
            x1,y1,x2,y2=r['box']
            if (r['color'].casefold()==color.casefold() and r['flat_color_fraction']>=.98
                and b[0]<=x1<x2<=b[2] and b[1]<=y1<y2<=b[3]
                and x2-x1==w and y2-y1==h):
                matches.append(r['box'])
        if len(matches)!=len(track) or len({r[1] for r in matches})!=1:
            continue
        matches.sort(key=lambda x:x[0])
        if any(a[2]>z[0] for a,z in zip(matches,matches[1:])):
            continue
        previous=matches[0][0]
        for n,r in zip(track,matches):
            s=n['style']
            s.update(backgroundColor=color,marginTop=0,marginBottom=0,marginRight=0,marginLeft=r[0]-previous)
            previous=r[2]
        ident=root['id']+'_flat_track'
        wrapper=dict(id=ident,kind='row',role='source-aligned artwork strip',
          style=dict(alignSelf='flex-start',width=matches[-1][2]-matches[0][0],height=h,
                     marginLeft=matches[0][0]-b[0],marginTop=matches[0][1]-b[1]),
          children=track)
        root['children']=[wrapper]+children[len(track):]
        changes.append(dict(group=item['group_id'],node=ident,children=[n['id'] for n in track],
                            source_boxes=matches))
    return result,changes
