"""Source-only rectangular control evidence; no page IDs or image-quality scores."""
from copy import deepcopy
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from mobile_feedback_v2_format.feedback import nodes
from viewport_v8.feedback_v5 import protected
from viewport_v4.live import ocr_evidence
from .evidence import bind

def rectangles(path):
    with Image.open(path) as im:a=np.asarray(im.convert('RGB')).astype(float)
    edge=np.zeros(a.shape[:2],bool)
    edge[:,1:]|=np.max(abs(a[:,1:]-a[:,:-1]),2)>10
    edge[1:,:]|=np.max(abs(a[1:]-a[:-1]),2)>10
    edge=nd.binary_closing(edge,structure=np.ones((3,3)))
    labels,_=nd.label(edge);result=[]
    for label,sl in enumerate(nd.find_objects(labels),1):
        y,x=sl;w=x.stop-x.start;h=y.stop-y.start
        if not (40<=w and 24<=h<=180):continue
        m=labels[y,x]==label;dx=max(3,round(w*.2));dy=max(3,round(h*.2))
        support=[m[:3,dx:-dx].any(0).mean(),m[-3:,dx:-dx].any(0).mean(),m[dy:-dy,:3].any(1).mean(),m[dy:-dy,-3:].any(1).mean()]
        if min(support)<.65:continue
        result.append(dict(source_box=[x.start,y.start,x.stop,y.stop],side_support=list(map(float,support))))
    return result

def frame_error(a,b):return sum(abs(x-y) for x,y in zip(a,b))

def filled_controls(path,color,region):
    # Low-contrast rounded controls may have no long straight vertical edge.
    # Use connected opaque fill, retaining the same source-box/label uniqueness
    # requirements. This does not relax geometry or edit-size acceptance gates.
    import re
    if not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color):return []
    target=np.array([int(color[i:i+2],16) for i in (1,3,5)])
    with Image.open(path) as im:rgb=np.asarray(im.convert('RGB')).astype(float)
    mask=np.max(abs(rgb-target),2)<=8
    bounded=np.zeros_like(mask);x1,y1,x2,y2=region
    bounded[max(0,int(np.ceil(y1))):min(mask.shape[0],int(y2)),max(0,int(np.ceil(x1))):min(mask.shape[1],int(x2))]=True
    mask=nd.binary_closing(mask & bounded,structure=np.ones((3,3)))
    labels,_=nd.label(mask);result=[]
    for label,sl in enumerate(nd.find_objects(labels),1):
        y,x=sl;w=x.stop-x.start;h=y.stop-y.start
        if w<40 or not 24<=h<=180:continue
        fraction=float((labels[y,x]==label).mean())
        if fraction<.75:continue
        result.append(dict(source_box=[x.start,y.start,x.stop,y.stop],method='source connected opaque fill',fill_color=color,fill_fraction=fraction))
    return result

def frame_bindings(local,entry,capture):
    rects=rectangles(entry['receipt']['reference']);result={};evidence=entry.get('_feedback_evidence') or ocr_evidence(entry)
    regions={g['id']:g['box'] for g in entry['preflight']['groups']}
    for g in local['locals']:
        bindings=bind(g['root'],evidence.get(g['group_id'],[]))
        def walk(n):
            # Leaf inputs are corrected by backend flex lowering, never rewritten.
            if n.get('children') and n['id'] in bindings and (n['kind']=='button' or n['style'].get('borderWidth',0)>0):
                box=bindings[n['id']]['source_box'];matches=[]
                for rect in rects:
                    b=rect['source_box']
                    if b[0]<=box[0] and b[1]<=box[1] and b[2]>=box[2] and b[3]>=box[3]:matches.append(rect)
                if not matches and n['kind']=='button':
                    for rect in filled_controls(entry['receipt']['reference'],n['style'].get('backgroundColor'),regions[g['group_id']]):
                        b=rect['source_box']
                        if b[0]<=box[0] and b[1]<=box[1] and b[2]>=box[2] and b[3]>=box[3]:matches.append(rect)
                if len(matches)==1:result[n['id']]=dict(matches[0],text_evidence=bindings[n['id']])
            for c in n.get('children',[]):walk(c)
        walk(g['root'])
    # A frame cannot identify two different controls.
    return {k:v for k,v in result.items() if sum(x['source_box']==v['source_box'] for x in result.values())==1}

def rectangle_repair(local,entry,capture):
    out=deepcopy(local);frames=frame_bindings(local,entry,capture)
    geometry={x['id']:x['box'] for x in capture['diagnostics']['dslGeometry']};changes=[];targets=[]
    def change(node,field,value):
        old=node['style'].get(field)
        if old!=value:changes.append(dict(node=node['id'],field=field,before=old,after=value));node['style'][field]=value
    for g in out['locals']:
        root=g['root'];children=root.get('children',[])
        if len(children)!=1 or root['kind'] not in ('row','column'):continue
        control=children[0];ident=control['id']
        if ident not in frames or ident not in geometry or root['id'] not in geometry:continue
        b=frames[ident]['source_box'];actual=geometry[ident];parent=geometry[root['id']]
        if frame_error(actual,b)<=3:continue
        pads=[b[0]-parent[0],parent[2]-b[2],b[1]-parent[1],parent[3]-b[3]]
        if not all(0<=v<=48 for v in pads) or max(abs(b[i]-actual[i]) for i in range(4))>24:continue
        style=control['style']
        if any(style.get(k,0)!=0 for k in ['margin','marginTop','marginLeft','marginRight','marginBottom']):continue
        if style.get('flex',0):continue
        for key,value in zip(['paddingLeft','paddingRight','paddingTop','paddingBottom'],pads):change(root,key,round(value,3))
        change(root,'alignItems','flex-start');change(root,'justifyContent','flex-start')
        change(control,'width',round(b[2]-b[0],3));change(control,'height',round(b[3]-b[1],3))
        targets.append(dict(node=ident,source=frames[ident],before=actual))
    assert protected(out)==protected(local)
    return out,dict(changes=changes,targets=targets)

def repair(local,entry,capture):
    from .underlines import repair as underline_repair
    result,proof=rectangle_repair(local,entry,capture)
    revised,extra=underline_repair(result,entry,capture)
    # Do not combine two adjustments to the same container field.
    if {(c['node'],c['field']) for c in proof['changes']} & {(c['node'],c['field']) for c in extra['changes']}:
        return result,proof
    return revised,dict(changes=proof['changes']+extra['changes'],targets=proof['targets']+extra['targets'])
