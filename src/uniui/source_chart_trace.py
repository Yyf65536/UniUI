"""Abstaining source-signal decoder for simple charts, not screenshot embedding.

Input is a declared chart crop from the source image, never rendered output or
scores. Emit a few color rectangles or one sparse polyline. No dense mosaic,
photo tracing, generated-image fitting, learned evaluation weights or page IDs.
"""
import numpy as np
from .chart_geometry import validate_chart


def proportion_bar(image):
    rgb=np.asarray(image.convert('RGB'));h,w=rgb.shape[:2]
    audit={'method':'source_color_runs_v1','source_crop_size':[w,h]}
    if w<40 or h<3 or w/h<12:return None,{**audit,'reason':'not_thin_horizontal_bar'}
    pixels=rgb.reshape(-1,3).astype(float)
    foreground=(pixels.min(axis=1)<215)&((pixels.max(axis=1)-pixels.min(axis=1)>35)|(pixels.max(axis=1)<210))
    if foreground.mean()<.45:return None,{**audit,'reason':'insufficient_solid_foreground'}
    quant=(pixels[foreground]//16).astype(int)
    keys,counts=np.unique(quant,axis=0,return_counts=True);order=np.argsort(-counts)
    palette=[]
    for idx in order:
        if counts[idx]<max(5,foreground.sum()*.012):continue
        members=pixels[foreground][np.all(quant==keys[idx],axis=1)];color=np.median(members,axis=0)
        if all(np.linalg.norm(color-p)>40 for p in palette):palette.append(color)
        if len(palette)>8:return None,{**audit,'reason':'too_many_colors_for_simple_bar'}
    if len(palette)<2:return None,{**audit,'reason':'fewer_than_two_segments'}
    distance=np.linalg.norm(rgb.astype(float)[:,:,None,:]-np.asarray(palette)[None,None,:,:],axis=3)
    label=distance.argmin(axis=2);label[distance.min(axis=2)>42]=-1
    col=[]
    for x in range(w):
        values,c=np.unique(label[:,x],return_counts=True);valid=values>=0
        if not valid.any() or c[valid].max()<h*.3:col.append(-1)
        else:col.append(int(values[valid][np.argmax(c[valid])]))
    runs=[];start=0
    for x in range(1,w+1):
        if x==w or col[x]!=col[start]:
            if col[start]>=0 and x-start>=max(2,w*.008):runs.append((start,x,col[start]))
            start=x
    if not 2<=len(runs)<=8 or sum(b-a for a,b,_ in runs)/w<.75:
        return None,{**audit,'reason':'fragmented_or_low_coverage'}
    # A genuine stacked bar has one occurrence per color; repeating textures
    # or a histogram must not get coerced into a small set of rectangles.
    if len({p for _,_,p in runs})!=len(runs):return None,{**audit,'reason':'repeated_colors_not_simple_bar'}
    rects=[]
    for a,b,index in runs:
        ys,xs=np.where(label[:,a:b]==index)
        y0,y1=int(ys.min()),int(ys.max())+1
        color='#'+''.join(f'{int(round(v)):02x}' for v in palette[index])
        rects.append({'box':[a/w,y0/h,(b-a)/w,(y1-y0)/h],'color':color})
    data={'version':1,'polylines':[],'rects':rects};validate_chart(data)
    return data,{**audit,'accepted':True,'rectangles':rects,
        'limitations':'Rectangular approximation; diagonal gaps/round corners not represented. No image pixels embedded.'}


def rdp(points,epsilon):
    if len(points)<=2:return points
    a,b=points[0],points[-1];v=b-a;length=np.linalg.norm(v)
    distances=np.linalg.norm(points-a,axis=1) if length==0 else np.abs(v[0]*(a[1]-points[:,1])-(a[0]-points[:,0])*v[1])/length
    index=int(np.argmax(distances))
    if distances[index]<=epsilon:return points[[0,-1]]
    return np.concatenate([rdp(points[:index+1],epsilon)[:-1],rdp(points[index:],epsilon)])


def dark_curve(image,canonical_size):
    # Connected-component selection rejects disconnected text and flat grids.
    from scipy.ndimage import label,find_objects
    rgb=np.asarray(image.convert('RGB')).astype(float);h,w=rgb.shape[:2]
    audit={'method':'source_dark_trace_v1','source_crop_size':[w,h]}
    if w<60 or h<20 or not 1.1<w/h<10:return None,{**audit,'reason':'unsupported_chart_shape'}
    mask=(rgb.max(axis=2)<140)&(rgb.max(axis=2)-rgb.min(axis=2)<24)
    labels,count=label(mask,structure=np.ones((3,3)));candidates=[];fragments={}
    for ident,slices in enumerate(find_objects(labels),1):
        if slices is None:continue
        ys,xs=slices
        if (xs.stop-xs.start)/w>=.65 and (ys.stop-ys.start)/h>=.12:candidates.append(ident)
        if (xs.stop-xs.start)/w>=.015 and (ys.stop-ys.start)/h>=.025:
            comp=labels==ident;pts=[]
            for x in range(xs.start,xs.stop):
                y=np.flatnonzero(comp[:,x])
                if len(y):pts.append((x,float(np.median(y))))
            fragments[ident]=np.asarray(pts,dtype=float)
    if len(candidates)!=1:return None,{**audit,'reason':'ambiguous_or_disconnected_trace','long_components':len(candidates)}
    chosen=[candidates[0]]
    # Tiny antialias/overlay-color breaks can separate a real trace. Join the
    # *identity* of uniquely contiguous fragments, but keep unobserved gaps as
    # separate polylines: no fabricated connecting segment.
    for direction in (-1,1):
        while True:
            edge=fragments[chosen[0]][0] if direction==-1 else fragments[chosen[-1]][-1]
            options=[]
            for ident,p in fragments.items():
                if ident in chosen:continue
                endpoint=p[-1] if direction==-1 else p[0]
                dx=(edge[0]-endpoint[0]) if direction==-1 else (endpoint[0]-edge[0])
                if 0<dx<=max(3,w*.012) and abs(edge[1]-endpoint[1])<=h*.04:options.append(ident)
            if len(options)>1:return None,{**audit,'reason':'ambiguous_fragment_continuation'}
            if not options:break
            if direction==-1:chosen.insert(0,options[0])
            else:chosen.append(options[0])
    coverage=sum(len(fragments[i]) for i in chosen)/w
    if coverage<.9:return None,{**audit,'reason':'insufficient_column_coverage','coverage':coverage}
    component=np.isin(labels,chosen)
    color=np.median(rgb[component],axis=0)
    # Correct vertical pixel-run width for local slope before converting to
    # canonical stroke width. Otherwise a steep curve looks artificially bold.
    widths=[]
    for ident in chosen:
        p=fragments[ident];slope=np.gradient(p[:,1],p[:,0])
        counts=(labels==ident).sum(axis=0)[p[:,0].astype(int)]
        widths.extend((counts/np.sqrt(1+slope*slope)).tolist())
    thickness=float(np.median(widths))*canonical_size[1]/h
    stroke=min(1.5,max(.35,thickness))
    lines=[];epsilons=[]
    for ident in chosen:
        canonical=fragments[ident]/np.array([w,h])*np.asarray(canonical_size)
        simplified=None
        for tolerance in (.2,.3,.4,.5,.6,.75,1.0):
            candidate=rdp(canonical,tolerance)
            if len(candidate)<=160:simplified=candidate;epsilons.append(tolerance);break
        if simplified is None:return None,{**audit,'reason':'too_complex_for_bounded_polyline'}
        lines.append({'points':(simplified/np.asarray(canonical_size)).tolist(),
                      'color':'#'+''.join(f'{int(round(v)):02x}' for v in color),'width':stroke})
    if sum(len(l['points']) for l in lines)>600:return None,{**audit,'reason':'too_many_total_points'}
    data={'version':1,'polylines':lines,'rects':[]};validate_chart(data)
    return data,{**audit,'accepted':True,'points':sum(len(l['points']) for l in lines),'source_column_coverage':coverage,
        'segments':len(lines),'simplification_epsilon_canonical_px':epsilons,'stroke_estimate':stroke,
        'limitations':'One unambiguous dark connected trace only. Grid/labels/colored traces handled separately. No generated pixels consulted.'}
