"""Recover flat page backgrounds independently of semantic group boundaries."""
from copy import deepcopy
import json

import numpy as np

from paper_source_rectangles_v1 import observe


def area(box):
    return (box[2]-box[0])*(box[3]-box[1])


def overlap(a,b):
    return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))


def planes(image, groups):
    pixels=np.asarray(image.convert('RGB'))
    h,w=pixels.shape[:2]
    bands,panels=[],[]
    for item in observe(image):
        x1,y1,x2,y2=item['box']
        a=area(item['box'])
        if a<.035*w*h:
            continue
        color=tuple(bytes.fromhex(item['color'][1:]))
        edges=(pixels[y1,x1:x2],pixels[y2-1,x1:x2],pixels[y1:y2,x1],pixels[y1:y2,x2-1])
        support=[float(np.mean(np.all(edge==color,axis=-1))) for edge in edges]
        if x1==0 and x2==w and min(support)>=.98 and item['flat_color_fraction']>=.6:
            bands.append(dict(box=item['box'],fill=item['color'],kind='full_width_band',edge_support=support))
            continue
        if not (min(support)>=.92 and .13<=item['flat_color_fraction']<=.9):
            continue
        matches=[]
        for g in groups:
            b=g['box']
            shared=overlap(item['box'],b)
            if shared>=.8*area(b) and shared/a>=.7 and a-shared>=.0075*w*h:
                matches.append(g['id'])
        if len(matches)==1:
            panels.append(dict(box=item['box'],fill=item['color'],kind='cross_frame_panel',
                               owner=matches[0],edge_support=support))
    if len(bands)<2 or sum(area(r['box']) for r in bands)<.65*w*h:
        bands=[]
    ordered=sorted(bands+panels,key=lambda r:(r['box'][1],r['box'][0]))
    if len(ordered)>8 or any(overlap(a['box'],b['box'])>0 for i,a in enumerate(ordered) for b in ordered[i+1:]):
        return []
    return ordered


def release_group_paint(local, groups, record):
    """Remove redundant group-wide fills while preserving every local semantic node."""
    out=deepcopy(local)
    boxes={g['id']:g['box'] for g in groups}
    changes=[]
    for item in out['locals']:
        root=item['root']
        color=root['style'].get('backgroundColor')
        gid=item['group_id']
        if not color:
            continue
        b=boxes[gid]
        supporting=[r for r in record if r['fill'].casefold()==color.casefold()
                    and overlap(b,r['box'])>=.6*area(b)]
        if supporting and len(supporting)==1:
            del root['style']['backgroundColor']
            changes.append(dict(group=gid,removed_color=color,source_plane=supporting[0]['box']))
    return out,changes


def styles(records):
    for r in records:
        x1,y1,x2,y2=r['box']
        yield dict(position='absolute',left=x1,top=y1,width=x2-x1,height=y2-y1,backgroundColor=r['fill'])


def html_planes(page, records, css):
    if not records:
        return page
    marker='<main style="'
    if page.count(marker)!=1:
        raise ValueError('EXPECTED_COMPILER_CANVAS')
    end=page.index('">',page.index(marker)+len(marker))
    elements=''.join(f'<div aria-hidden="true" style="{css(dict(style,zIndex=-1,pointerEvents="none"))}"></div>'
                     for style in styles(records))
    return page[:end]+';isolation:isolate">'+elements+page[end+2:]


def rn_planes(code, records):
    if not records:
        return code
    start=code.index('testID="uniform-viewport"')
    end=code.index('}}>',code.index('backgroundColor:',start))+3
    elements=''.join('<View pointerEvents="none" style={'+json.dumps(style)+'}/>' for style in styles(records))
    return code[:end]+elements+code[end:]
