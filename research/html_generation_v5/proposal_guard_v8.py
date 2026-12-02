"""Arm-neutral source-constraint guard for model-generated proposals.

Accept/reject entire group payloads. Never rewrite styles or read an image
similarity metric. Thresholds are fixed from the original development pages.
"""
from collections import defaultdict
from pathlib import Path
import subprocess
import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment
from viewport_v4.common import ROOT,read,save,sha
from viewport_v4.live import ocr_evidence
from viewport_v8.source_layout import norm,union
from paper_source_rectangles_v1 import observe,for_group
from run_blind_eval_twenty import recognize

TOLERANCE_PX=8


def source_lines(case):
    result={}
    for gid,rows in ocr_evidence(case['entry']).items():
        keys=defaultdict(list)
        for row in rows:
            key=norm(row['text'])
            if len(key)>=8:keys[key].append(row)
        result[gid]=[dict(v[0],key=k) for k,v in keys.items() if len(v)==1]
    return result


def features(case,folder,output,node):
    output.mkdir(parents=True,exist_ok=True);result_file=output/'FEATURES.json'
    screenshot=folder/'render/GeneratedScreen.png';html=folder/'index.html'
    signature=dict(screenshot_sha256=sha(screenshot),html_sha256=sha(html),source_sha256=case['entry']['receipt']['reference_sha256'])
    if result_file.exists():
        result=read(result_file);assert result['bindings']==signature;return result
    bindings_file=output/'INPUT_BINDINGS.json'
    if bindings_file.exists():assert read(bindings_file)==signature
    else:save(bindings_file,signature)
    source=source_lines(case)
    if (output/'DOM_SOURCE.json').exists():assert read(output/'DOM_SOURCE.json')==source
    else:save(output/'DOM_SOURCE.json',source)
    if not (output/'DOM_TEXT.json').exists():
        subprocess.run([node,str(Path(__file__).with_name('capture_text_v7.cjs')),str(html),str(output/'DOM_SOURCE.json'),str(output/'DOM_TEXT.json'),*map(str,case['entry']['receipt']['canvas'])],check=True,timeout=90)
    dom=defaultdict(list)
    for row in read(output/'DOM_TEXT.json')['rows']:dom[(row['group'],row['key'])].append(row)
    (output/'ocr').mkdir(exist_ok=True)
    ocr,binding=recognize(screenshot,output/'ocr',ROOT/'.local/evaluation-vision-ocr-v1')
    pixels=observe(Image.open(screenshot).convert('RGB'));groups={}
    for group in case['entry']['preflight']['groups']:
        gid=group['id'];frame=group['box'];pred=defaultdict(list)
        for item in ocr['observations']:
            x,y,w,h=item['box']
            if frame[0]<=x+w/2<frame[2] and frame[1]<=y+h/2<frame[3]:pred[norm(item['text'])].append([x,y,x+w,y+h])
        anchors={}
        for s in source[gid]:
            key=s['key'];a=s['canonical_box'];ds=dom[(gid,key)];ps=pred[key]
            anchor=dict(text=s['text'],source_xyxy=a,found=False,dom_lines=len(ds[0]['lines']) if len(ds)==1 else None)
            if len(ps)==1:box=ps[0];mode='ocr'
            elif len(ds)==1:box=union(ds[0]['lines']);mode='dom'
            else:anchors[key]=anchor;continue
            anchor.update(found=True,mode=mode,box=box,
                center_error=max(abs((a[i]+a[i+2]-box[i]-box[i+2])/2) for i in (0,1)),
                width_error=abs((a[2]-a[0])-(box[2]-box[0])))
            anchors[key]=anchor
        def surfaces(rows):
            out=defaultdict(list)
            for r in for_group(rows,group):
                b=r['box']
                if r['intersection_fraction']>=.95 and r['color']!='#ffffff' and r['flat_color_fraction']>=.8 and b[2]-b[0]>=20 and b[3]-b[1]>=8:out[r['color']].append(b)
            for color in out:out[color].sort(key=lambda b:(b[1],b[0],b[3],b[2]))
            return out
        targets=surfaces(case['source_rectangles']);observed=surfaces(pixels);surface_records={}
        for color,boxes in targets.items():
            candidate=observed.get(color,[]);assignment={}
            if candidate:
                cost=np.array([[max(abs(x-y) for x,y in zip(a,b)) for b in candidate] for a in boxes])
                i,j=linear_sum_assignment(cost);assignment=dict(zip(i.tolist(),j.tolist()))
            for i,a in enumerate(boxes):
                record=dict(color=color,source_xyxy=a,found=i in assignment)
                if i in assignment:
                    b=candidate[assignment[i]];record.update(box=b,boundary_error=max(abs(x-y) for x,y in zip(a,b)))
                surface_records[color+':'+str(i)]=record
        groups[gid]=dict(anchors=anchors,surfaces=surface_records)
    result=dict(bindings=signature,groups=groups,ocr_binding=binding,score_inputs_used=False,threshold_px=TOLERANCE_PX)
    save(result_file,result);return result


def decide(first,proposal):
    """No new source-line, wrap, anchor or colored-surface regression."""
    reasons=[]
    for key,a in first['anchors'].items():
        b=proposal['anchors'][key]
        if a['found'] and not b['found'] and len(key)>=12:
            reasons.append(dict(kind='lost_source_line',text=a['text']))
        if a['dom_lines']==1 and b['dom_lines'] is not None and b['dom_lines']>1:
            reasons.append(dict(kind='new_source_line_wrap',text=a['text'],before=1,after=b['dom_lines']))
        if a['found'] and b['found'] and a['mode']==b['mode']:
            for measure in ('center_error','width_error'):
                if b[measure]>TOLERANCE_PX and b[measure]-a[measure]>TOLERANCE_PX:
                    reasons.append(dict(kind='text_'+measure,text=a['text'],before=a[measure],after=b[measure]))
    for key,a in first['surfaces'].items():
        b=proposal['surfaces'][key]
        if a['found'] and not b['found']:
            reasons.append(dict(kind='lost_source_surface',source=a['source_xyxy'],color=a['color']))
        elif a['found'] and b['found'] and b['boundary_error']>TOLERANCE_PX and b['boundary_error']-a['boundary_error']>TOLERANCE_PX:
            reasons.append(dict(kind='surface_boundary',source=a['source_xyxy'],color=a['color'],before=a['boundary_error'],after=b['boundary_error']))
    return dict(accept=not reasons,reasons=reasons,policy='Fixed source constraints, no image-similarity score and no payload rewriting.')
