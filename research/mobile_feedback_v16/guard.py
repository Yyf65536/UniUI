"""One symmetric geometric guard for historical/model feedback transactions."""
from pathlib import Path
from viewport_v4.common import read, save
from viewport_v8.feedback_v5 import protected
from mobile_feedback_v2_format.feedback import text_boxes, distance, nodes
from .measurement import attach,unchanged
from .repair import correspond, geometry_nonregression
from .frames import frame_bindings, frame_error


def iou(a,b):
    z=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return z/max(1e-9,(a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-z)


def validate(source,candidate,entry,dest):
    source,candidate,dest=map(Path,(source,candidate,dest))
    dest.mkdir(parents=True,exist_ok=False)
    a,b=read(source/'local.json'),read(candidate/'local.json')
    assert protected(a)==protected(b),'CONTENT_TREE_OR_LEAF_STYLE_CHANGED'
    old,new=read(source/'render/GeneratedScreen.json'),read(candidate/'render/GeneratedScreen.json')
    assert new['typechecked'] and not new['pageErrors']
    entry,old=attach(entry,a,old,source/'render/GeneratedScreen.png',dest/'ocr')
    _,new=attach(entry,b,new,candidate/'render/GeneratedScreen.png',dest/'ocr')
    bind=correspond(a,entry);ix=nodes(a);old_dom,new_dom=text_boxes(old),text_boxes(new)
    failures=[];gains=[]
    if not geometry_nonregression(read(source/'STRONG_GATE.json'),read(candidate/'STRONG_GATE.json')):
        failures.append(dict(reason='GEOMETRY_REGRESSION'))
    if old_dom.keys()!=new_dom.keys():failures.append(dict(reason='TEXT_IDENTITIES_CHANGED'))
    for ident,box in old_dom.items():
        if ident not in new_dom:continue
        if ix.get(ident,{}).get('kind')!='text':continue
        if unchanged(old,new,ident):continue
        if ident not in bind or ident not in old['_feedback_boxes']:
            if max(abs(x-y) for x,y in zip(box,new_dom[ident]))>1:
                failures.append(dict(node=ident,reason='UNANCHORED_TEXT_MOVED'))
            continue
        if ident not in new['_feedback_boxes']:
            failures.append(dict(node=ident,reason='BOUND_RENDER_OCR_LOST'));continue
        target=bind[ident]['source_box'];before=old['_feedback_boxes'][ident];after=new['_feedback_boxes'][ident]
        gain=distance(before,target)-distance(after,target);gains.append(gain)
        if gain < -1:failures.append(dict(node=ident,reason='SYMMETRIC_POSITION_REGRESSION',gain=gain))
        if iou(after,target)+.002<iou(before,target):
            failures.append(dict(node=ident,reason='SOURCE_TEXT_EXTENT_REGRESSION',before=iou(before,target),after=iou(after,target)))
    frames=frame_bindings(a,entry,old)
    geo=lambda cap:{x['id']:x['box'] for x in cap['diagnostics']['dslGeometry']}
    ga,gb=geo(old),geo(new)
    for ident,frame in frames.items():
        if ident in ga and ident in gb and frame_error(gb[ident],frame['source_box'])>frame_error(ga[ident],frame['source_box'])+1:
            failures.append(dict(node=ident,reason='CONTROL_FRAME_REGRESSION'))
    result=dict(accepted=not failures,input=str(source),candidate=str(candidate),folder=str(source if failures else candidate),failures=failures,
                source_position_gain=sum(gains),source_bound_texts=len(gains),scores_used=False)
    save(dest/'RESULT.json',result)
    return result
