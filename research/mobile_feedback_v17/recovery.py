"""Recover source-visible text placed outside its owned region by generation.

Only a single-text centered container is eligible. Leaf styles and dimensions
remain exact. Actual OCR must recover the label before accepting a proposal.
"""
from copy import deepcopy
from mobile_feedback_v2_format.feedback import nodes,descendants,text_boxes,distance
from viewport_v8.feedback_v5 import protected
from .repair import correspond


def repair(local,entry,capture):
    out=deepcopy(local);ix=nodes(out);bindings=correspond(out,entry)
    dom=text_boxes(capture);ocr=capture.get('_feedback_boxes',{})
    changes=[];targets=[]
    for group in out['locals']:
        region=next(g['box'] for g in entry['preflight']['groups'] if g['id']==group['group_id'])
        def walk(node,parent=None):
            for child in node.get('children',[]):walk(child,node)
            if not node.get('children') or node['id']==group['root']['id']:return
            ids=[i for i in descendants(node) if ix[i]['kind']=='text' and i in dom]
            if len(ids)!=1:return
            ident=ids[0]
            if ident in ocr or ident not in bindings or any(t['text']==ident for t in targets):return
            source=bindings[ident]['source_box'];actual=dom[ident]
            if not (source[0]>=region[0] and source[1]>=region[1] and source[2]<=region[2] and source[3]<=region[3]):return
            if actual[1]>=region[1] and actual[3]<=region[3]:return
            style=node['style']
            if not parent or parent['kind']!='row' or parent['style'].get('alignItems')!='center':return
            delta=(source[1]+source[3]-actual[1]-actual[3])/2
            if abs(delta)<2:return
            # Cross-axis margin moves the existing box inside its centered
            # track; padding would enlarge that box and worsen its overflow.
            key='marginTop' if delta>0 else 'marginBottom';old=style.get(key,style.get('margin',0))
            if type(old) not in (int,float):return
            value=min(48,old+min(24,round(abs(delta)*8)/4))
            if value<=old:return
            changes.append(dict(node=node['id'],field=key,before=style.get(key),after=value))
            targets.append(dict(node=node['id'],text=ident,source_box=source,before_dom=actual,expected_region=region))
            style[key]=value
        walk(group['root'])
    assert protected(out)==protected(local)
    return out,dict(changes=changes,targets=targets)


def recovered_gain(proof,after):
    observed=after.get('_feedback_boxes',{})
    for target in proof['targets']:
        ident=target['text'];source=target['source_box']
        if ident not in observed:return False
        if distance(observed[ident],source)+1>=distance(target['before_dom'],source):return False
    return bool(proof['targets'])
