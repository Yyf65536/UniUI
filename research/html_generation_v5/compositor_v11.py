"""Preserve a proven canvas underlay through narrow source surround strips."""
from copy import deepcopy
import numpy as np
from paper_pipeline_html_v1 import matched_ten,matched_deepseek

_original=matched_ten.common_paint


def common_paint(shallow,local,entry,record,image):
    shallow,local,changes=_original(shallow,local,entry,record,image)
    if not record['closed'] or not record['surround'] or 'gradient' in shallow['background']:
        return shallow,local,changes
    # The existing underlay requires a closed, source-observed perimeter.
    # Its old reveal rule also required2% exterior support per group. That
    # incorrectly hides a valid page panel behind group fills when the page
    # has a narrow, e.g.8px, outer surround. Retain the absolute256px witness.
    pixels=np.asarray(image.convert('RGB'));panel=record['closed'];x1,y1,x2,y2=panel['box']
    inside=np.array(list(bytes.fromhex(panel['fill'][1:])));outside=np.array(list(bytes.fromhex(record['surround'][1:])))
    owners={g['id']:g['box'] for g in entry['preflight']['groups']};out=deepcopy(local);changes=list(changes)
    for item in out['locals']:
        style=item['root']['style'];color=style.get('backgroundColor')
        if color not in (panel['fill'],record['surround']):continue
        a,b,c,d=map(round,owners[item['group_id']]);patch=pixels[b:d,a:c];y,x=np.ogrid[b:d,a:c]
        interior=(x>x1)&(x<x2-1)&(y>y1)&(y<y2-1);exterior=(x<x1)|(x>=x2)|(y<y1)|(y>=y2)
        support_in=int(np.count_nonzero(interior&np.all(patch==inside,axis=2)))
        support_out=int(np.count_nonzero(exterior&np.all(patch==outside,axis=2)))
        if support_in>=max(256,round((c-a)*(d-b)*.02)) and support_out>=256:
            del style['backgroundColor']
            changes.append(dict(group=item['group_id'],prior_color=color,interior_support=support_in,
                exterior_support=support_out,rule='closed_source_underlay_with_narrow_surround_v11',
                source_panel=panel,geometry_and_children_unchanged=True))
    return shallow,out,changes


def enable():
    matched_ten.common_paint=common_paint
    matched_deepseek.common_paint=common_paint
