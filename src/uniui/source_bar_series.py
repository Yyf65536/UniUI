"""Source-only measurement for already declared dense red/green bar charts.

Not a general raster vectorizer: require one bar baseline, regular spacing,
rectangular narrow components, two colors, and a prior executable bar owner.
Never inspect generated images, scores, page IDs, or change text/other art.
"""
from collections import Counter
from copy import deepcopy
import math
import numpy as np
from scipy.ndimage import label,find_objects
from .chart_geometry import validate_chart


def measure_vertical_bars(image,canonical_size):
    rgb=np.asarray(image.convert('RGB')).astype(float);h,w=rgb.shape[:2]
    audit={'schema':'source-baseline-bars-v1','source_size':[w,h],
        'limits':'Measured rectangular foreground only. No data-value recovery; unrelated non-baseline components are excluded and counted. No generated output or score used.'}
    def decline(reason,**values):return None,{**audit,'accepted':False,'reason':reason,**values}
    if w<80 or h<20 or not 2<w/h<20:return decline('unsupported_chart_shape')
    r,g,b=[rgb[:,:,i] for i in range(3)]
    masks=[(r-g>30)&(r-b>20),(g-r>20)&(g-b>10)]
    components=[];total_area=sum(int(m.sum()) for m in masks)
    for family,mask in enumerate(masks):
        labels,_=label(mask)
        for ident,sl in enumerate(find_objects(labels),1):
            if sl is None:continue
            ys,xs=sl;ww,hh=xs.stop-xs.start,ys.stop-ys.start
            member=labels[sl]==ident;area=int(member.sum())
            if hh<3:continue
            components.append({'family':family,'box':[xs.start,ys.start,ww,hh],
                'bottom':ys.stop,'area':area,'fill':area/(ww*hh),
                'color':np.median(rgb[sl][member],axis=0)})
    if len(components)<12:return decline('too_few_color_components')
    votes=Counter(c['bottom'] for c in components)
    ranked=votes.most_common()
    if len(ranked)>1 and ranked[0][1]==ranked[1][1]:return decline('ambiguous_baseline')
    baseline=ranked[0][0]
    selected=[c for c in components if abs(c['bottom']-baseline)<=1]
    audit.update(components=len(components),baseline_native=baseline,selected=len(selected),
        excluded_components=len(components)-len(selected))
    if not 12<=len(selected)<=512:return decline('bounded_series_count')
    if len(selected)<.85*len(components) or baseline<h*.7:return decline('inconsistent_or_high_baseline')
    selected_area=sum(c['area'] for c in selected)
    fraction=selected_area/max(1,total_area);audit['supported_color_area_fraction']=fraction
    if fraction<.9:return decline('too_much_unexplained_colored_content')
    if {c['family'] for c in selected}!={0,1}:return decline('two_color_bar_families_required')
    if any(c['box'][1]==0 for c in selected):return decline('bar_touches_crop_top')
    if any(c['fill']<.7 or c['box'][2]*canonical_size[0]/w>3 or c['box'][2]/w>.025 for c in selected):
        return decline('non_rectangular_or_wide_foreground')
    selected.sort(key=lambda c:c['box'][0])
    if any(a['box'][0]+a['box'][2]>bb['box'][0] for a,bb in zip(selected,selected[1:])):
        return decline('overlapping_component_columns')
    centers=np.array([c['box'][0]+c['box'][2]/2 for c in selected]);gaps=np.diff(centers)
    median=float(np.median(gaps));regular=float(np.mean((gaps>=median*.5)&(gaps<=median*1.75)))
    audit.update(median_spacing_native=median,regular_spacing_fraction=regular)
    if median<=0 or regular<.9 or (selected[-1]['box'][0]+selected[-1]['box'][2]-selected[0]['box'][0])/w<.6:
        return decline('irregular_or_narrow_series')
    palette={i:'#'+''.join(f'{int(round(v)):02x}' for v in np.median([c['color'] for c in selected if c['family']==i],axis=0)) for i in (0,1)}
    data={'version':2,'kind':'vertical_bars','baseline':baseline/h,'bars':[
        {'x':c['box'][0]/w,'width':c['box'][2]/w,'top':c['box'][1]/h,'color':palette[c['family']]} for c in selected]}
    validate_chart(data)
    return data,{**audit,'accepted':True,'palette':palette,'bars':len(selected),
        'maximum_baseline_adjustment_native_px':max(abs(c['bottom']-baseline) for c in selected)}


def _eligible(geom):
    if geom.get('version')!=1 or geom['polylines'] or len(geom['rects'])<12:return False
    rects=geom['rects'];bottoms=[r['box'][1]+r['box'][3] for r in rects]
    if max(bottoms)-min(bottoms)>.03 or sum(r['box'][2]<=.025 for r in rects)<len(rects)*.95:return False
    return True


def refine_dense_bar_series(dsl,native,canvas_size):
    out=deepcopy(dsl);events=[];sx,sy=native.width/canvas_size[0],native.height/canvas_size[1]
    for group in out['children']:
        gx,gy=group['style']['offset'];gw,gh=group['style']['width'],group['style']['height']
        for node in group['children']:
            geom=node.get('properties',{}).get('chartGeometry')
            if geom is None:continue
            validate_chart(geom)
            if not _eligible(geom):continue
            style=node['style'];lx,ly=style['offset'];w,h=style['width'],style['height']
            event={'leaf':node['id'],'original_style':deepcopy(style),'original_geometry':deepcopy(geom)}
            if any(k in style or k in node['properties'] for k in ('backgroundColor','borderWidth','borderRadius','opacity')):
                events.append({**event,'action':'abstain','reason':'decorated_chart_surface'});continue
            if lx<0 or ly<0 or lx+w>gw or ly+h>gh:
                events.append({**event,'action':'abstain','reason':'declared_owner_bounds'});continue
            # The existing owner group bounds a vertical search, never the whole
            # screenshot. Include space above a wrongly cropped chart leaf;
            # text there is not erased, only baseline-connected bars are read.
            rect=[math.floor((gx+lx)*sx),math.floor(gy*sy),math.ceil((gx+lx+w)*sx),math.ceil((gy+ly+h)*sy)]
            if rect[0]<0 or rect[1]<0 or rect[2]>native.width or rect[3]>native.height:
                events.append({**event,'action':'abstain','reason':'native_owner_bounds'});continue
            canonical=[(rect[2]-rect[0])/sx,(rect[3]-rect[1])/sy]
            measured,audit=measure_vertical_bars(native.crop(rect),canonical)
            if measured is not None:
                node['properties']['chartGeometry']=measured
                style.update(offset=[rect[0]/sx-gx,rect[1]/sy-gy],width=canonical[0],height=canonical[1])
            events.append({**event,'action':'source_bar_series' if measured else 'abstain','native_crop':rect,'measurement':audit,
                'new_style':deepcopy(style) if measured else None})
    return out,{'schema':'declared-dense-bar-repair-v1','events':events,
        'policy':'Uniform source-only rule on prior dense-bar owners; full group bounded search; all other text/content/art unchanged. Uncertain cases abstain, source style and geometry retained.'}
