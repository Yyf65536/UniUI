"""Source-supported underlined input tracks; bounded container edits only."""
from copy import deepcopy
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from viewport_v4.live import ocr_evidence
from viewport_v8.source_layout import norm
from viewport_v8.feedback_v5 import protected

def strokes(path):
    with Image.open(path) as im:a=np.asarray(im.convert('RGB')).astype(float)
    mask=np.zeros(a.shape[:2],bool)
    mask[3:-3]=np.minimum(np.max(abs(a[3:-3]-a[:-6]),2),np.max(abs(a[3:-3]-a[6:]),2))>10
    mask=nd.binary_opening(mask,structure=np.ones((1,40)))
    labels,_=nd.label(mask);out=[]
    for sl in nd.find_objects(labels):
        y,x=sl
        if y.stop-y.start<=3:out.append([x.start,y.start,x.stop,y.stop])
    return sorted(out,key=lambda b:(round(b[1]/8),b[0]))

def repair(local,entry,capture):
    out=deepcopy(local);lines=strokes(entry['receipt']['reference']);geo={x['id']:x['box'] for x in capture['diagnostics']['dslGeometry']}
    # Native high-resolution source detections are canonical for stroke ownership.
    # Keep the separate symmetric render-scale OCR for post-render movement checks.
    evidence=ocr_evidence(entry);changes=[];targets=[]
    groups={g['id']:g['box'] for g in entry['preflight']['groups']}
    def change(n,key,value):
        old=n['style'].get(key,0)
        if type(old) not in (float,int):return
        value=round(old+max(-24,min(24,value-old)),3)
        if key.startswith('padding'):value=max(0,min(48,value))
        if value!=old:changes.append(dict(node=n['id'],field=key,before=n['style'].get(key),after=value));n['style'][key]=value
    for group in out['locals']:
        root=group['root'];items=[];parents={};desc={}
        def walk(n):
            items.append(n);owned={n['id']}
            for c in n.get('children',[]):parents[c['id']]=n;owned.update(walk(c))
            desc[n['id']]=owned;return owned
        walk(root)
        if root['kind']!='column' or not any(n['kind']=='input' for n in items):continue
        separators=[n for n in items if n['kind']=='separator' and n['style'].get('backgroundColor') and type(n['style'].get('height')) in (int,float) and 0<n['style']['height']<=3 and n['style'].get('width')=='100%']
        if len(separators)<2:continue
        region=groups[group['group_id']]
        source=[b for b in lines if b[0]>=region[0] and b[2]<=region[2] and b[1]>=region[1] and b[3]<=region[3]]
        if len(source)!=len(separators):continue
        # Ordered one-to-one line correspondence is allowed only with at least
        # two independently recognized label anchors, including an input value.
        anchored=0;input_anchor=False;valid=True
        for sep,line in zip(separators,source):
            parent=parents[sep['id']];siblings=parent['children'];idx=siblings.index(sep)
            if idx==0:valid=False;break
            owner=siblings[idx-1];labels=[n for n in items if n['id'] in desc[owner['id']] and n['kind'] in ('text','input')]
            matches=[]
            for n in labels:
                text=n.get('text') if n['kind']=='text' else n.get('value') or n.get('placeholder')
                found=[e for e in evidence.get(group['group_id'],[]) if norm(e['text'])==norm(text or '') and norm(text or '')]
                if len(found)==1:matches.append((n,found[0]))
            if not matches:continue
            for node,e in matches:
                b=e['canonical_box']
                if not (line[0]-1<=b[0] and line[2]+1>=b[2] and 0<=line[1]-b[3]<=16):valid=False;break
                input_anchor|=node['kind']=='input'
            if not valid:break
            anchored+=1
        if not valid or anchored<2 or not input_anchor:continue
        if root['id'] not in geo or any(s['id'] not in geo for s in separators):continue
        start=len(changes);rb=geo[root['id']];left=min(b[0] for b in source);right=max(b[2] for b in source)
        change(root,'paddingLeft',left-rb[0]);change(root,'paddingRight',rb[2]-right)
        # Use the first anchored line for one shared vertical translation.
        dy=source[0][1]-geo[separators[0]['id']][1]
        change(root,'paddingTop',root['style'].get('paddingTop',0)+dy)
        paired={s['id']:b for s,b in zip(separators,source)}
        for n in items:
            if n is root or not n.get('children'):continue
            bs=[b for sid,b in paired.items() if sid in desc[n['id']]]
            if not bs:continue
            if n['kind']=='column' and len(bs)==1 and type(n['style'].get('width')) in (int,float) and not n['style'].get('flex'):
                change(n,'width',bs[0][2]-bs[0][0])
            if n['kind']=='row' and len(n['children'])==2:
                a,b=n['children'];aa=[v for sid,v in paired.items() if sid in desc[a['id']]];bb=[v for sid,v in paired.items() if sid in desc[b['id']]]
                if len(aa)==len(bb)==1 and abs(aa[0][1]-bb[0][1])<=3 and 0<=bb[0][0]-aa[0][2]<=48:
                    change(n,'gap',bb[0][0]-aa[0][2])
        if len(changes)>start:
            targets.extend(dict(node=s['id'],source=dict(source_box=b,method='ordered source strokes with two exact OCR anchors including input'),before=geo[s['id']],underlined_input=True) for s,b in zip(separators,source))
    assert protected(out)==protected(local)
    return out,dict(changes=changes,targets=targets)
