"""Uniform source-signal refinement of already executable simple chart leaves.

Opaque model artwork is NOT replaced, since its grids/labels may be inseparable.
This deliberately abstains when the DSL has no explicit geometric ownership.
"""
from copy import deepcopy
import math
from .source_chart_trace import proportion_bar,dark_curve
from .chart_geometry import validate_chart


def refine_declared_charts(dsl,native,canvas_size):
    out=deepcopy(dsl);events=[];sx,sy=native.width/canvas_size[0],native.height/canvas_size[1]
    for group in out['children']:
        gx,gy=group['style']['offset']
        for node in group['children']:
            geom=node.get('properties',{}).get('chartGeometry')
            if geom is None:continue
            if geom.get('version')==2:
                validate_chart(geom)
                events.append({'leaf':node['id'],'action':'abstain','reason':'typed_bar_series_already_explicit'})
                continue
            validate_chart(geom);s=node['style'];lx,ly=s['offset'];w,h=s['width'],s['height']
            rect=[math.floor((gx+lx)*sx),math.floor((gy+ly)*sy),math.ceil((gx+lx+w)*sx),math.ceil((gy+ly+h)*sy)]
            if rect[0]<0 or rect[1]<0 or rect[2]>native.width or rect[3]>native.height:
                events.append({'leaf':node['id'],'action':'abstain','reason':'native_crop_outside_source'});continue
            crop=native.crop(rect);new=None;audit={}
            curves=[line for line in geom['polylines'] if len(line['points'])>10 and max(int(line['color'][i:i+2],16) for i in (1,3,5))<150]
            if w/h>=12 and 2<=len(geom['rects'])<=8 and not geom['polylines']:
                new,audit=proportion_bar(crop)
            elif len(curves)==1 and w>=80 and h>=20:
                new,audit=dark_curve(crop,(w,h))
                if new is not None:
                    new['polylines']+=[deepcopy(line) for line in geom['polylines'] if line is not curves[0]]
                    new['rects']=deepcopy(geom['rects'])
            else:audit={'reason':'no_separable_supported_simple_chart'}
            if new is not None:
                try:validate_chart(new)
                except ValueError as exc:new=None;audit={**audit,'reason':'combined_geometry_limit','validation':str(exc)}
            if new is not None:node['properties']['chartGeometry']=new
            events.append({'leaf':node['id'],'action':'source_geometry_refined' if new is not None else 'abstain','native_crop':rect,'measurement':audit})
    return out,{'schema':'source-declared-chart-refine-v1','events':events,
        'scope':'Existing executable geometric ownership only. Does not recover chart semantics from opaque model art or remove its text/axes.'}
