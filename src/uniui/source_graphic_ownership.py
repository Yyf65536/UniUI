"""Source-occurrence ownership for small, duplicated colored wave decorations.

Not a global shape/text deduplicator. Only nearby wave declarations in overlapping
groups are considered. Exactly one simple source component is required; multiple
real waves or an ambiguous signal preserve the original declarations unchanged.
"""
from copy import deepcopy
import math
import re
import numpy as np
from .source_chart_trace import rdp
from .source_witness import intersection
from .chart_geometry import validate_chart


def global_box(group,node):
    gs,s=group['style'],node['style']
    return [gs['offset'][0]+s['offset'][0],gs['offset'][1]+s['offset'][1],s['width'],s['height']]


def _wave_candidates(dsl):
    candidates=[]
    for g in dsl['children']:
        for n in g['children']:
            desc=n.get('description','')+' '+n.get('properties',{}).get('description','')
            s=n['style']
            if (n['type'] in ('image','icon') and re.search(r'\b(wav(?:y|e|es)|squiggle)\b|波浪|波形',desc,re.I)
                and 8<=s['width']<=100 and 2<=s['height']<=24 and s['width']/s['height']>=2.5):
                candidates.append((g,n))
    return candidates


def _one_wave(image,canonical_scale):
    from scipy.ndimage import label,find_objects
    rgb=np.asarray(image.convert('RGB')).astype(float)
    mask=(rgb.max(axis=2)-rgb.min(axis=2)>65)&(rgb.min(axis=2)<190)
    labels,_=label(mask,structure=np.ones((3,3)));components=[]
    for ident,s in enumerate(find_objects(labels),1):
        if s is None:continue
        ys,xs=s;w,h=xs.stop-xs.start,ys.stop-ys.start
        if w*canonical_scale>=8 and 2.5<=w/h<=25 and (labels[s]==ident).sum()>=w:
            components.append((ident,xs,ys))
    if len(components)!=1:return None,{'reason':'source_wave_count_not_one','count':len(components)}
    ident,xs,ys=components[0];comp=labels==ident;points=[];counts=[]
    for x in range(xs.start,xs.stop):
        yy=np.flatnonzero(comp[:,x])
        if len(yy):points.append([x,float(np.median(yy))]);counts.append(len(yy))
    if len(points)/(xs.stop-xs.start)<.95:return None,{'reason':'sparse_wave'}
    points=np.asarray(points);simple=rdp(points*canonical_scale,.20)/canonical_scale
    signs=np.sign(np.diff(simple[:,1]));signs=signs[signs!=0]
    turns=int((signs[1:]!=signs[:-1]).sum())
    if turns<3 or len(simple)>80:return None,{'reason':'not_a_simple_oscillating_wave','turns':turns}
    origin=np.array([xs.start,ys.start]);size=np.array([xs.stop-xs.start,ys.stop-ys.start])
    color=np.median(rgb[comp],axis=0);width=min(4,max(.4,float(np.median(counts))*canonical_scale))
    geom={'version':1,'polylines':[{'points':((simple-origin)/size).tolist(),
        'color':'#'+''.join(f'{int(round(v)):02x}' for v in color),'width':width}],'rects':[]}
    validate_chart(geom)
    return (origin.tolist(),size.tolist(),geom),{'source_wave_count':1,'turns':turns,'points':len(simple)}


def reconcile_waves(dsl,native,canvas_size):
    out=deepcopy(dsl);candidates=_wave_candidates(out);events=[];visited=set()
    scale=canvas_size[0]/native.width
    if abs(scale-canvas_size[1]/native.height)>.002:return out,{'events':[],'reason':'nonuniform_native_scale'}
    for start in range(len(candidates)):
        if start in visited:continue
        indices={start};changed=True
        while changed:
            changed=False
            for i,(g,n) in enumerate(candidates):
                if i in indices or i in visited:continue
                a=global_box(g,n)
                for j in list(indices):
                    og,on=candidates[j];b=global_box(og,on)
                    ga=[*g['style']['offset'],g['style']['width'],g['style']['height']]
                    gb=[*og['style']['offset'],og['style']['width'],og['style']['height']]
                    if (g['id']!=og['id'] and intersection(ga,gb)>0
                        and abs(a[0]+a[2]/2-b[0]-b[2]/2)<=max(a[2],b[2])
                        and abs(a[1]+a[3]/2-b[1]-b[3]/2)<=max(16,2*max(a[3],b[3]))):
                        indices.add(i);changed=True;break
        visited.update(indices)
        if len(indices)<2:continue
        cluster=[candidates[i] for i in sorted(indices)];boxes=[global_box(g,n) for g,n in cluster]
        bounds=[max(0,math.floor((min(b[0] for b in boxes)-8)/scale)),max(0,math.floor((min(b[1] for b in boxes)-8)/scale)),
            min(native.width,math.ceil((max(b[0]+b[2] for b in boxes)+8)/scale)),
            min(native.height,math.ceil((max(b[1]+b[3] for b in boxes)+8)/scale))]
        measured,audit=_one_wave(native.crop(bounds),scale)
        event={'candidates':[n['id'] for g,n in cluster],'native_crop_bounds':bounds,**audit}
        if measured is None:events.append({**event,'action':'abstain'});continue
        local,size,geometry=measured
        actual=[(local[0]+bounds[0])*scale,(local[1]+bounds[1])*scale,size[0]*scale,size[1]*scale]
        owners=[]
        for g,n in cluster:
            s=g['style'];x,y=s['offset']
            if actual[0]>=x-2 and actual[1]>=y-2 and actual[0]+actual[2]<=x+s['width']+2 and actual[1]+actual[3]<=y+s['height']+2:
                owners.append((g,n))
        if not owners:events.append({**event,'action':'abstain','reason':'no_containing_owner'});continue
        owners.sort(key=lambda pair:(pair[0].get('properties',{}).get('grouping_layer')!='overlay',
                    pair[0]['style']['width']*pair[0]['style']['height'],pair[1]['id']))
        owner,node=owners[0];before=deepcopy(node)
        node['style'].update(offset=[actual[0]-owner['style']['offset'][0],actual[1]-owner['style']['offset'][1]],width=actual[2],height=actual[3])
        node.pop('chartGeometry',None);node.setdefault('properties',{})['chartGeometry']=geometry
        removed=[]
        for g,n in cluster:
            if n is node:continue
            removed.append(deepcopy(n));g['children'].remove(n)
        events.append({**event,'action':'single_source_occurrence_owner','owner':node['id'],'source_global_box':actual,
            'owner_before':before,'suppressed_declarations':removed})
    return out,{'schema':'source-small-wave-ownership-v1','events':events,
        'scope':'Source-only small colored oscillating decorations; ambiguous/multiple source waves untouched. Suppressed nodes preserved in audit, original DSL unchanged.'}
