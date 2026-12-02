"""Hierarchy-first source repair, conservative measured spacing, no image scores.

All proposals retain content, order, actions, node IDs and leaf styles. Axis
changes require independent source ordering. Surface changes only fill missing
container backgrounds with a dominant source color. Spacing uses existing
0..48 values and a 24px trust region, followed by strict compilation/rendering.
"""
from copy import deepcopy
import json, math, statistics
import numpy as np
from PIL import Image
from viewport_v4.live import ocr_evidence
from viewport_v8.source_layout import union, direction, texts
from mobile_feedback_v2_format.feedback import nodes, descendants, text_boxes, distance
from viewport_v8.feedback_v5 import protected
from .evidence import bind
from .frames import frame_bindings, frame_error


def correspond(local, entry):
    evidence=entry.get('_feedback_evidence') or ocr_evidence(entry); result={}
    for g in local['locals']:
        result.update(bind(g['root'], evidence.get(g['group_id'], [])))
    return result


def axis_repair(shallow, local, entry):
    sh, out=deepcopy(shallow),deepcopy(local); bindings=correspond(out,entry); changes=[]
    plans={g['id']:g for g in sh['groups']}
    frames=frame_bindings(out,entry,None)
    regions={g['id']:g['box'] for g in entry['preflight']['groups']}
    def walk(n,gid,isroot=False):
        kids=n.get('children',[]); visible=[c for c in kids if texts(c)]
        if n['kind'] in ('row','column') and len(visible)>=2 and all(c['id'] in bindings for c in visible):
            support=[bindings[c['id']] for c in visible]; ids=[i for b in support for i in b['source_ocr_ids']]
            wanted=direction([b['source_box'] for b in support]) if len(ids)==len(set(ids)) else None
            if wanted and wanted!=n['kind']:
                changes.append(dict(node=n['id'],field='kind',before=n['kind'],after=wanted,source_support=support))
                n['kind']=wanted
                if isroot:plans[gid]['layout']=wanted
        for c in kids:walk(c,gid)
    for g in out['locals']:
        root=g['root'];kids=root.get('children',[]);style=root['style']
        if root['kind']=='row' and len(kids)==1 and kids[0]['kind']=='button' and style.get('alignItems')=='stretch':
            child=kids[0];cs=child['style'];frame=frames.get(child['id']);region=regions[g['group_id']]
            if frame and not any(k in cs for k in ('width','flex','alignSelf','margin','marginLeft','marginRight')) and type(cs.get('height')) in (int,float):
                expected=[region[0]+style.get('paddingLeft',0),region[1]+style.get('paddingTop',0),region[2]-style.get('paddingRight',0),region[1]+style.get('paddingTop',0)+cs['height']]
                box=frame['source_box'];width=box[2]-box[0];height=box[3]-box[1]
                # A unique wide source control nearly fills the existing padded
                # track. For a sole auto-width child, row stretch is vertical;
                # column stretch restores the intended horizontal extent.
                # No numeric limits, leaf styles, declared width or flex change.
                if width>=3*height and max(abs(a-b) for a,b in zip(expected,box))<=24:
                    support=dict(frame,method='single auto-width button with source-proven horizontal stretch track',projected_track=expected)
                    changes.append(dict(node=root['id'],field='kind',before='row',after='column',source_support=[support]))
                    root['kind']='column';plans[g['group_id']]['layout']='column'
        walk(root,g['group_id'],True)
    restored=deepcopy(out); ix=nodes(restored)
    for c in changes:ix[c['node']]['kind']=c['before']
    assert restored==local
    return sh,out,dict(changes=changes,bindings=bindings)


def surface_repair(local,entry):
    out=deepcopy(local); changes=[]; regions={g['id']:g['box'] for g in entry['preflight']['groups']}
    with Image.open(entry['receipt']['reference']) as im:
        rgb=np.asarray(im.convert('RGB')); h,w=rgb.shape[:2]
    for g in out['locals']:
        n=g['root']; style=n['style']; old=style.get('backgroundColor')
        if not n.get('children') or old not in (None,'transparent'):continue
        x1,y1,x2,y2=regions[g['group_id']]
        x1,y1,x2,y2=max(0,math.ceil(x1)),max(0,math.ceil(y1)),min(w,math.floor(x2)),min(h,math.floor(y2))
        sample=rgb[y1:y2:2,x1:x2:2].reshape(-1,3)
        if len(sample)<100:continue
        bins=sample//8; unique,counts=np.unique(bins,axis=0,return_counts=True); mode=unique[counts.argmax()]
        mask=np.all(bins==mode,axis=1); support=float(mask.mean())
        if support<.85:continue
        color=np.median(sample[mask],axis=0).astype(int)
        value='#'+''.join(f'{v:02x}' for v in color)
        # Filling an already matching transparent surface is unnecessary.
        changes.append(dict(node=n['id'],field='backgroundColor',before=old,after=value,
            source_region=[x1,y1,x2,y2],dominant_pixel_fraction=support))
        style['backgroundColor']=value
    assert protected(out)==protected(local)
    return out,dict(changes=changes)


def spacing_repair(local, entry, capture, pass_index):
    out=deepcopy(local); ix=nodes(out); bindings=correspond(out,entry); actual=capture.get('_feedback_boxes',{})
    changes=[]; proposals=[]
    for group in out['locals']:
        root=group['root']
        def visit(n,depth,parent=None):
            kids=n.get('children',[])
            if kids:
                # Every visible text leaf needs a source/render correspondence.
                # OCR omissions must not authorize moving unmatched siblings.
                dom=text_boxes(capture)
                ids=sorted(i for i in descendants(n) if ix[i]['kind']=='text' and i in dom)
                matched=[i for i in ids if i in bindings and i in actual]
                if matched and len(matched)==len(ids):
                    offsets=[[((bindings[i]['source_box'][a]+bindings[i]['source_box'][a+2])-(actual[i][a]+actual[i][a+2]))/2 for i in matched] for a in (0,1)]
                    center=[statistics.median(v) for v in offsets]
                    # Root-first translations move a coherent subtree together;
                    # inconsistent displacement belongs to descendants.
                    coherent=[max(v)-min(v)<=4 for v in offsets]
                    if any(ok and abs(v)>1.5 for ok,v in zip(coherent,center)):
                        proposals.append(dict(node=n['id'],parent=parent['id'] if parent else None,depth=depth,ids=matched,subtree=descendants(n),offset=center,coherent=coherent))
            for c in kids:visit(c,depth+1,n)
        visit(root,0)
    owned=set(); accepted=[]
    for p in sorted(proposals,key=lambda p:(-p['depth'],-len(p['ids']),p['node'])):
        if owned.intersection(p['subtree']):continue
        n=ix[p['node']];s=n['style'];ops=[]
        main=0 if n['kind']=='row' or (n['kind']=='button' and n.get('layout')=='row') else 1
        for axis,(left,right) in enumerate([('paddingLeft','paddingRight'),('paddingTop','paddingBottom')]):
            if not p['coherent'][axis] or abs(p['offset'][axis])<=1.5:continue
            parent=ix.get(p['parent']);extent='width' if axis==0 else 'height'
            cross_center=(parent and parent['kind'] in ('row','column') and
                axis==(1 if parent['kind']=='row' else 0) and parent['style'].get('alignItems')=='center' and
                type(parent['style'].get(extent)) in (int,float) and extent not in s and
                n['kind'] in ('row','column') and not s.get('borderWidth',0) and s.get('backgroundColor') in (None,'transparent'))
            if cross_center:
                # For an intrinsic-size child in a fixed centered cross track,
                # margins translate its existing box. Padding enlarges that box
                # and can create overflow while trying to move its caption.
                ml,mr=left.replace('padding','margin'),right.replace('padding','margin')
                a,b=s.get(ml,s.get('margin',0)),s.get(mr,s.get('margin',0))
                if type(a) in (int,float) and type(b) in (int,float):
                    delta=round(max(-24,min(24,p['offset'][axis]))*4)/4
                    if delta<=b and -delta<=a:na,nb=a+delta,b-delta
                    elif delta>0:na,nb=a+min(24,2*delta),b
                    else:na,nb=a,b+min(24,-2*delta)
                    if 0<=na<=48 and 0<=nb<=48:
                        ops += [dict(node=n['id'],field=ml,before=s.get(ml),after=na),dict(node=n['id'],field=mr,before=s.get(mr),after=nb)]
                        continue
            a=s.get(left,s.get('padding',0));b=s.get(right,s.get('padding',0))
            if type(a) not in (int,float) or type(b) not in (int,float):continue
            align=s.get('justifyContent','flex-start') if axis==main else s.get('alignItems','stretch')
            delta=max(-24,min(24,p['offset'][axis]))
            # Balanced padding keeps the available child track unchanged.
            # Works for flex-start, center and flex-end without changing sizes.
            delta=round(delta*4)/4
            # Centered contents can move inside a stable outer box, without
            # displacing the entire button just to align its label.
            if align=='center' and (delta>b or -delta>a):
                na,nb=(a+2*delta,b) if delta>0 else (a,b-2*delta)
                if 0<=na<=48 and 0<=nb<=48 and max(abs(na-a),abs(nb-b))<=24:
                    ops += [dict(node=n['id'],field=left,before=s.get(left),after=na),dict(node=n['id'],field=right,before=s.get(right),after=nb)]
                continue
            delta=max(-a,min(b,delta))
            if abs(delta)<.5:continue
            if not (0<=a+delta<=48 and 0<=b-delta<=48):continue
            ops += [dict(node=n['id'],field=left,before=s.get(left),after=a+delta),dict(node=n['id'],field=right,before=s.get(right),after=b-delta)]
        if not ops:continue
        if len(changes)+len(ops)>16:break
        for op in ops:s[op['field']]=op['after']
        changes+=ops;owned.update(p['subtree']);accepted.append({k:v for k,v in p.items() if k!='subtree'})
    assert protected(out)==protected(local)
    return out,dict(changes=changes,targets=accepted,pass_index=pass_index,bindings=bindings)


def geometry_nonregression(before,after):
    # Validator and one-pixel tolerance stay unchanged. Existing violations
    # may disappear or shrink; none may be introduced or made larger.
    key=lambda x:tuple(x.get(k) for k in ('code','node','group','other_node','id','path'))
    prior={key(x):x for x in before['issues']}
    for x in after['issues']:
        old=prior.get(key(x))
        if old is None:return False
        if x==old:continue
        def severity(v):
            b=v.get('actual_box',v.get('box',v.get('actual_line_box'))); region=v.get('expected_region')
            if region is None and v.get('viewport'):region=[0,0,*v['viewport']]
            if b is not None and region is not None:
                return sum(max(0,z) for z in (region[0]-b[0],region[1]-b[1],b[2]-region[2],b[3]-region[3]))
            return None
        a,b=severity(old),severity(x)
        if a is None or b is None or b>a+1e-6:return False
    return True


def symmetric_accept(local,entry,before,after,gate_before,gate_after,proof,kind):
    if not geometry_nonregression(gate_before,gate_after):return False,'GEOMETRY_REGRESSION'
    old_dom,new_dom=text_boxes(before),text_boxes(after)
    old,new=before.get('_feedback_boxes',{}),after.get('_feedback_boxes',{})
    if old_dom.keys()!=new_dom.keys():return False,'TEXT_ID_SET_CHANGED'
    if kind=='surface':
        if any(max(abs(x-y) for x,y in zip(old_dom[i],new_dom[i]))>1e-6 for i in old_dom):return False,'SURFACE_CHANGED_LAYOUT'
        return True,'SOURCE_DOMINANT_SURFACE_WITH_UNCHANGED_LAYOUT'
    bindings=correspond(local,entry); ix=nodes(local)
    changed={c['node'] for c in proof['changes']};affected={i for c in changed for i in descendants(ix[c])}
    affected|={'uniui-checkbox-mark::'+i for i in affected}
    gain=0
    for i in old_dom:
        if i not in affected and max(abs(x-y) for x,y in zip(old_dom[i],new_dom[i]))>1:return False,'UNRELATED_TEXT_MOVED'
    for i in old:
        from .measurement import unchanged
        if unchanged(before,after,i):continue
        if i in bindings and i not in new:return False,'BOUND_RENDER_OCR_LOST'
        if i in bindings and i in new and ix.get(i,{}).get('kind')=='text':
            a,b=distance(old[i],bindings[i]['source_box']),distance(new[i],bindings[i]['source_box'])
            if b>a+1:return False,'MATCHED_TEXT_REGRESSED'
            gain+=a-b
    return (gain>=1,'SOURCE_POSITION_IMPROVED' if gain>=1 else 'NO_SOURCE_POSITION_GAIN')


def legacy_accept(local,entry,before,after,gate_before,gate_after,proof,kind):
    good,reason=symmetric_accept(local,entry,before,after,gate_before,gate_after,proof,kind)
    if good:return good,reason
    if kind=='axis' and reason=='NO_SOURCE_POSITION_GAIN' and len(gate_after['issues'])<len(gate_before['issues']):
        # A broken row can merge or clip OCR words, making the old OCR anchor
        # unavailable. Require independent source-axis evidence, strictly fewer
        # unchanged-validator issues, and the original DOM nonregression test.
        assert proof['changes'] and all(c['field']=='kind' and c.get('source_support') for c in proof['changes'])
        from mobile_feedback_v4.repair import accept as dom_accept
        supported,why=dom_accept(local,entry,before,after,gate_before,gate_after,proof,kind)
        if supported:return True,'SOURCE_AXIS_AND_GEOMETRY_REPAIR_WITH_DOM_POSITION_PROOF'
    return good,reason


def accept(local,entry,before,after,gate_before,gate_after,proof,kind):
    good,reason=legacy_accept(local,entry,before,after,gate_before,gate_after,proof,kind)
    if kind=='recovery' and reason=='NO_SOURCE_POSITION_GAIN':
        from .recovery import recovered_gain
        if recovered_gain(proof,after):
            good,reason=True,'SOURCE_VISIBLE_TEXT_RECOVERED_BY_OCR_WITH_INVARIANTS'
    if kind=='frames' and reason=='NO_SOURCE_POSITION_GAIN' and geometry_nonregression(gate_before,gate_after):
        geom={v['id']:v['box'] for v in after['diagnostics']['dslGeometry']}
        targets=proof['targets']
        if targets and all(frame_error(geom[t['node']],t['source']['source_box'])+1<frame_error(t['before'],t['source']['source_box']) for t in targets):
            good,reason=True,'SOURCE_CONTROL_FRAME_IMPROVED_TEXT_NONREGRESSION'
    if not good:return good,reason
    if kind=='frames':
        geom={v['id']:v['box'] for v in after['diagnostics']['dslGeometry']}
        for target in proof['targets']:
            if target.get('underlined_input') and not (target['node'] in geom and frame_error(geom[target['node']],target['source']['source_box'])+1<frame_error(target['before'],target['source']['source_box'])):
                return False,'SOURCE_UNDERLINED_INPUT_TRACK_NOT_IMPROVED'
    if kind.startswith('spacing'):
        bindings=correspond(local,entry);old=before.get('_feedback_boxes',{});new=after.get('_feedback_boxes',{})
        def iou(a,b):
            inter=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
            return inter/max(1e-9,(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-inter)
        for ident in old.keys()&new.keys()&bindings.keys():
            from .measurement import unchanged
            if unchanged(before,after,ident):continue
            source=bindings[ident]['source_box']
            if iou(new[ident],source)+.002<iou(old[ident],source):return False,'SOURCE_TEXT_EXTENT_REGRESSION'
        frames=frame_bindings(local,entry,before)
        geometry=lambda c:{v['id']:v['box'] for v in c['diagnostics']['dslGeometry']}
        a,b=geometry(before),geometry(after)
        for ident,target in frames.items():
            if ident in a and ident in b and frame_error(b[ident],target['source_box'])>frame_error(a[ident],target['source_box'])+1:
                return False,'SOURCE_CONTROL_FRAME_REGRESSION'
    return good,reason
