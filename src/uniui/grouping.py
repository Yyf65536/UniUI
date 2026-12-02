"""Reference-grounded grouping, validation and local evidence. No score access.

Geometry/anchor tests are diagnostics, not ground-truth semantic accuracy.
Inputs and rejected outputs are preserved; no silent fallback to old grouping.
"""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import re

from PIL import Image, ImageDraw
from .dsl import extract_json_from_markdown
from .fullpage_metrics import load_srgb
from .io_utils import encode_image, read_json, write_json, write_text
from .llm import with_retries


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def box_values(value):
    if not isinstance(value, dict): raise ValueError('GROUP_BOX_SCHEMA')
    result=[value.get(k) for k in ('x1','y1','x2','y2')]
    if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in result):
        raise ValueError('GROUP_BOX_NONFINITE')
    return result


def intersection(a,b):
    return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))


def area(a): return max(0,a[2]-a[0])*max(0,a[3]-a[1])


def contains_center(box,atom):
    x,y=(atom[0]+atom[2])/2,(atom[1]+atom[3])/2
    return box[0]<=x<box[2] and box[1]<=y<box[3]


def compact_atoms(uied,canvas):
    """Stable detector IDs; keep text, class and coordinates, drop bulky metadata."""
    rows=[]; rejected=[]; seen=set()
    for i,c in enumerate(uied.get('compos',[])):
        if not isinstance(c,dict):
            rejected.append({'index':i,'reason':'invalid_detector'});continue
        p=c.get('position',{})
        if not isinstance(p,dict):
            rejected.append({'index':i,'reason':'invalid_position'});continue
        box=[p.get(k) for k in ('column_min','row_min','column_max','row_max')]
        if not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in box):
            rejected.append({'index':i,'reason':'invalid_coordinate'});continue
        if not (0<=box[0]<box[2]<=canvas[0] and 0<=box[1]<box[3]<=canvas[1]):
            rejected.append({'index':i,'reason':'outside_canvas_or_empty','box':box});continue
        text=c.get('text_content','') if c.get('class')=='Text' else ''
        fingerprint=(c.get('class'),str(text),tuple(box))
        if fingerprint in seen:
            rejected.append({'index':i,'reason':'exact_duplicate'});continue
        seen.add(fingerprint)
        rows.append({'id':f'a{i}', 'source_id':c.get('id'), 'class':c.get('class','unknown'),
                     'text':str(text or ''), 'canvas_box':box})
    return rows,rejected


def uncovered_foreground(data,reference_path):
    """Conservative ink-band heuristic, independent of missing OCR detections.

    2px boundary tolerance; ignore one-pixel lines and tiny specks. This is a
    review signal, not semantic segmentation or a saliency quality score.
    """
    import numpy as np
    from PIL import ImageColor
    image,_=load_srgb(reference_path,assume_untagged_srgb=True)
    pixels=np.asarray(image,dtype=np.int16)
    background=np.array(ImageColor.getrgb(data['backgroundColor']),dtype=np.int16)
    missing=np.max(np.abs(pixels-background),axis=2)>32
    for g in data['groups']:
        b=box_values(g['boundingBox'])
        x1,y1=max(0,math.floor(b[0])-2),max(0,math.floor(b[1])-2)
        x2,y2=min(image.width,math.ceil(b[2])+2),min(image.height,math.ceil(b[3])+2)
        missing[y1:y2,x1:x2]=False
    active=np.flatnonzero(missing.sum(axis=1)>=2).tolist()
    bands=[];start=end=None
    for y in active+[None]:
        if start is not None and (y is None or y>end+1):
            ys,xs=np.where(missing[start:end+1])
            if len(xs)>=16 and end-start+1>=3 and int(xs.max()-xs.min()+1)>=3:
                bands.append({'box':[int(xs.min()),start,int(xs.max())+1,end+1],'foreground_pixels':len(xs)})
            start=end=None
        if y is not None:
            if start is None:start=y
            end=y
    return {'unassigned_foreground_regions':bands,'unassigned_foreground_pixels':int(missing.sum()),
            'policy':'RGB difference >32 from declared background; 2px box margin; bands >=16px ink, >=3px height/width; detector-independent heuristic, not semantic ground truth'}


def validate_grouping(data,canvas,atoms,max_groups=8,reference_path=None):
    errors=[];warnings=[];valid=[];ids=set()
    if not isinstance(data,dict): return {'valid':False,'errors':['GROUP_ROOT_OBJECT'],'warnings':[]}
    if data.get('canvas')!=list(canvas): errors.append('GROUP_CANVAS_MISMATCH')
    if not isinstance(data.get('backgroundColor'),str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',data['backgroundColor']): errors.append('GROUP_BACKGROUND_COLOR')
    groups=data.get('groups')
    if not isinstance(groups,list) or not 2<=len(groups)<=max_groups:
        return {'valid':False,'errors':errors+['GROUP_COUNT'],'warnings':[]}
    anchors={a['id']:a for a in atoms if a['text']}
    all_anchors={a['id']:a for a in atoms}
    for g in groups:
        if not isinstance(g,dict): errors.append('GROUP_OBJECT');continue
        gid=g.get('id')
        if not isinstance(gid,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,47}',gid) or gid in ids or gid=='root':
            errors.append('GROUP_ID_INVALID_OR_DUPLICATE');continue
        ids.add(gid)
        if any(not isinstance(g.get(k),str) or not g[k].strip() for k in ('name','explanation')): errors.append(f'{gid}:GROUP_SEMANTICS_MISSING')
        if g.get('layer') not in ('base','overlay'): errors.append(f'{gid}:GROUP_LAYER')
        if g.get('confidence') not in ('high','medium','low'): errors.append(f'{gid}:GROUP_CONFIDENCE')
        if g.get('confidence')=='low': warnings.append(f'{gid}:LOW_CONFIDENCE_REQUIRES_REVIEW')
        try: box=box_values(g.get('boundingBox'))
        except ValueError as e: errors.append(f'{gid}:{e}');continue
        if not all(float(v).is_integer() for v in box): errors.append(f'{gid}:GROUP_INTEGER_COORDINATES')
        if not (0<=box[0]<box[2]<=canvas[0] and 0<=box[1]<box[3]<=canvas[1]): errors.append(f'{gid}:GROUP_OUTSIDE_CANVAS');continue
        valid.append((g,box))
        evidence=g.get('evidence_anchor_ids')
        if not isinstance(evidence,list) or any(not isinstance(k,str) for k in evidence):
            errors.append(f'{gid}:ANCHOR_ID_LIST');continue
        if len(set(evidence))!=len(evidence): errors.append(f'{gid}:DUPLICATE_EVIDENCE')
        for aid in evidence:
            if aid not in all_anchors: errors.append(f'{gid}:UNKNOWN_DETECTOR_ANCHOR:{aid}')
            elif not contains_center(box,all_anchors[aid]['canvas_box']): errors.append(f'{gid}:EVIDENCE_OUTSIDE:{aid}')
        if not any(aid in anchors for aid in evidence) and any(contains_center(box,a['canvas_box']) for a in anchors.values()): errors.append(f'{gid}:TEXT_GROUP_WITHOUT_TEXT_EVIDENCE')
    for i,(a,ab) in enumerate(valid):
        for b,bb in valid[i+1:]:
            overlap=intersection(ab,bb)
            if a.get('layer')==b.get('layer')=='base' and overlap>1:
                errors.append(f'BASE_GROUP_OVERLAP:{a["id"]}:{b["id"]}')
    covered=[];uncut=[];missing=[];cuts=[]
    for aid,a in anchors.items():
        owners=[(g,b) for g,b in valid if contains_center(b,a['canvas_box'])]
        if not owners: missing.append(aid);continue
        covered.append(aid)
        fraction=max(intersection(b,a['canvas_box'])/area(a['canvas_box']) for _,b in owners)
        if fraction>=.8: uncut.append(aid)
        else: cuts.append({'id':aid,'max_fraction':round(fraction,4)})
    coverage=len(covered)/len(anchors) if anchors else 1
    intact=len(uncut)/len(anchors) if anchors else 1
    if coverage<.95: errors.append('TEXT_CENTER_COVERAGE_BELOW_95_PERCENT')
    if intact<.90: errors.append('INTACT_TEXT_COVERAGE_BELOW_90_PERCENT')
    if missing: warnings.append('UNCOVERED_TEXT_ANCHORS')
    if cuts: warnings.append('CUT_TEXT_ANCHORS')
    # OCR misses embedded button labels. Small visual detector boxes provide
    # independent boundary evidence, while large parent/background detections
    # may legitimately span several semantic regions and are not hard gates.
    controls=[a for a in atoms if not a['text'] and area(a['canvas_box'])<=.15*canvas[0]*canvas[1]]
    control_cuts=[];uncovered_controls=[]
    for a in controls:
        fractions=[intersection(b,a['canvas_box'])/area(a['canvas_box']) for _,b in valid]
        best=max(fractions,default=0)
        if best==0:uncovered_controls.append(a['id'])
        elif best<.85:control_cuts.append({'id':a['id'],'box':a['canvas_box'],'max_fraction':round(best,4)})
    if control_cuts:errors.append('SMALL_VISUAL_COMPONENT_CUT_BY_GROUP_BOUNDARY')
    if controls and len(uncovered_controls)/len(controls)>.05:errors.append('SMALL_VISUAL_COMPONENT_COVERAGE_BELOW_95_PERCENT')
    pixel_audit=None
    if reference_path is not None and not errors:
        pixel_audit=uncovered_foreground(data,reference_path)
        if pixel_audit['unassigned_foreground_regions']:errors.append('VISIBLE_FOREGROUND_WITHOUT_GROUP_REVIEW_REQUIRED')
    return {'valid':not errors,'errors':errors,'warnings':warnings,'text_anchor_count':len(anchors),
            'text_center_coverage':coverage,'intact_text_coverage':intact,'uncovered_anchor_ids':missing,
            'cut_text_anchors':cuts,'groups':len(groups),
            'small_visual_component_count':len(controls),'cut_visual_components':control_cuts,
            'uncovered_visual_component_ids':uncovered_controls,'validation_version':'text-visual-pixel-v3' if reference_path else 'text-and-small-visual-v2',
            'pixel_coverage':pixel_audit,
            'qualification':'Detector coverage and valid boxes are not semantic precision or human ground truth.'}


def draw_overlay(image_path,groups,out):
    image,_=load_srgb(image_path,assume_untagged_srgb=True);draw=ImageDraw.Draw(image)
    for i,g in enumerate(groups):
        try: b=box_values(g['boundingBox'])
        except (ValueError,KeyError,TypeError): continue
        if not (0<=b[0]<b[2]<=image.width and 0<=b[1]<b[3]<=image.height): continue
        color=['#d62728','#0072b2','#009e73','#cc79a7','#e69f00'][i%5]
        draw.rectangle(b,outline=color,width=2)
        draw.text((b[0]+3,b[1]+3),str(g.get('id',i)),fill=color,stroke_width=1,stroke_fill='white')
    image.save(out)


def grouping_messages(prompt,screenshot,overlay=None,native_reference=None):
    content=[{'text':prompt},{'text':'CLEAN REFERENCE — sole target content; coordinates use specified canvas.'},
             {'image':'data:image/png;base64,'+encode_image(screenshot)}]
    if overlay:
        content.extend([{'text':'DIAGNOSTIC OVERLAY — proposed boxes only; not reference content.'},
                        {'image':'data:image/png;base64,'+encode_image(overlay)}])
    if native_reference:
        with Image.open(native_reference) as im: size=list(im.size)
        content.extend([{'text':f'CLEAN NATIVE DETAIL {size} — same page before downsampling. Use this to verify tiny labels; boxes must still use CANVAS coordinates, not native pixels.'},
                        {'image':'data:image/png;base64,'+encode_image(native_reference)}])
    return [{'role':'user','content':content}]


def regenerate_grouping(sample,canvas,client,retry,prompts,out,max_groups=8,native_reference=None):
    out.mkdir(parents=True,exist_ok=False)
    if native_reference: check_native_reference(sample.screenshot,native_reference)
    atoms,rejected=compact_atoms(read_json(sample.uied_json),canvas.size)
    old=read_json(sample.grouping_json)
    write_json(out/'old-grouping.json',old)
    write_json(out/'atoms.json',{'atoms':atoms,'rejected':rejected})
    proposals=[]
    for i,g in enumerate(old if isinstance(old,list) else []):
        try: b=box_values(g.get('boundingBox'))
        except (AttributeError,ValueError): continue
        proposals.append({'proposal_index':i,'box':b})
    common='\nCANVAS: '+json.dumps(list(canvas.size))+'\nMAX_GROUPS: '+str(max_groups)
    common+='\nCOMPACT DETECTOR EVIDENCE (fallible):\n'+json.dumps(atoms,ensure_ascii=False,separators=(',',':'))
    # Preserve old geometry for audit, but do not anchor the new model to bad
    # historical boundaries (e.g. a stale boundary through a real button).
    write_json(out/'old-geometry-proposals-not-sent.json',proposals)
    proposal_prompt=prompts.load('grouping/propose.md')+common
    states=[];data=None;validation=None
    # Always one independent visual review; one extra validation repair at most.
    for stage in ('proposal','visual_review','validation_repair'):
        if stage=='validation_repair' and validation['valid']: break
        if stage=='proposal': prompt=proposal_prompt;overlay=None
        else:
            prompt=prompts.load('grouping/propose.md')+'\n'+prompts.load('grouping/review.md')+common
            prompt+='\nCURRENT PROPOSAL:\n'+json.dumps(data,ensure_ascii=False)
            prompt+='\nAUTOMATIC VALIDATION:\n'+json.dumps(validation,ensure_ascii=False)
            overlay=out/f'{states[-1]["stage"]}-overlay.png'
            if not overlay.exists(): overlay=None
        response=with_retries(client,grouping_messages(prompt,sample.screenshot,overlay,native_reference),True,retry)
        write_text(out/f'{stage}-response.txt',response)
        try:
            data=extract_json_from_markdown(response)
            validation=validate_grouping(data,canvas.size,atoms,max_groups,reference_path=sample.screenshot)
        except (ValueError,TypeError) as exc:
            data={'invalid_previous_response':response[:12000]}
            validation={'valid':False,'errors':['GROUP_PARSE:'+type(exc).__name__],'warnings':[]}
        write_json(out/f'{stage}.json',data)
        write_json(out/f'{stage}-validation.json',validation)
        if isinstance(data,dict) and isinstance(data.get('groups'),list):
            draw_overlay(sample.screenshot,[g for g in data['groups'] if isinstance(g,dict)],out/f'{stage}-overlay.png')
        states.append({'stage':stage,'validation':validation})
        write_json(out/'progress.json',states)
    if not validation['valid']:
        raise ValueError('GROUPING_REJECTED_AFTER_BOUNDED_REVIEW')
    write_json(out/'accepted.json',data)
    write_json(out/'accepted_function.json',data['groups'])
    draw_overlay(sample.screenshot,data['groups'],out/'accepted-overlay.png')
    manifest={'schema':'grounded-grouping-v1','canvas':list(canvas.size),
              'source_image_sha256':sha(sample.screenshot),'source_uied_sha256':sha(sample.uied_json),
              'source_pixel_sha256':pixel_sha(sample.screenshot),
              'native_pixel_sha256':pixel_sha(native_reference) if native_reference else None,
              'old_grouping_sha256':sha(sample.grouping_json),'accepted_sha256':sha(out/'accepted.json'),
              'grouping_calls':len(states),'states':states,'rejected_detectors':rejected,
              'semantics_verified':'model_review_only_not_human_gold','source_files_unchanged':True}
    write_json(out/'manifest.json',manifest)
    return data,atoms


def pixel_sha(path):
    image,_=load_srgb(path,assume_untagged_srgb=True)
    return hashlib.sha256(str(image.size).encode()+image.tobytes()).hexdigest()


def check_native_reference(canonical_path,native_path):
    canonical,_=load_srgb(canonical_path,assume_untagged_srgb=True)
    native,_=load_srgb(native_path,assume_untagged_srgb=True)
    if abs(canonical.height-native.height*canonical.width/native.width)>1:
        raise ValueError('NATIVE_REFERENCE_ASPECT_MISMATCH')
    resized=native if native.size==canonical.size else native.resize(canonical.size,Image.Resampling.LANCZOS)
    if resized.tobytes()!=canonical.tobytes(): raise ValueError('NATIVE_REFERENCE_PIXEL_MISMATCH')
    return native


def load_accepted_grouping(directory,sample,canvas,max_groups=8):
    """Reuse only a verified same-input sidecar, never a stale page's boxes."""
    directory=Path(directory)
    manifest=read_json(directory/'manifest.json')
    if (manifest.get('schema')!='grounded-grouping-v1'
        or manifest.get('source_pixel_sha256')!=pixel_sha(sample.screenshot)
        or manifest.get('source_uied_sha256')!=sha(sample.uied_json)
        or manifest.get('accepted_sha256')!=sha(directory/'accepted.json')):
        raise ValueError('GROUPING_SOURCE_OR_ARTIFACT_HASH_MISMATCH')
    expected_native=manifest.get('native_pixel_sha256')
    native=getattr(sample,'native_screenshot',None)
    if expected_native is not None and (native is None or pixel_sha(native)!=expected_native):
        raise ValueError('GROUPING_NATIVE_HASH_MISMATCH')
    atoms,_=compact_atoms(read_json(sample.uied_json),canvas.size)
    data=read_json(directory/'accepted.json')
    validation=validate_grouping(data,canvas.size,atoms,max_groups,reference_path=sample.screenshot)
    if not validation['valid']: raise ValueError('REUSED_GROUPING_INVALID')
    return data,atoms


def shallow_from_groups(data):
    return {'type':'screen','id':'root','style':{'width':data['canvas'][0],'height':data['canvas'][1],
             'backgroundColor':data['backgroundColor'],'offset':[0,0]},'properties':{'layout':'column'},
            'children':[{'type':'container','id':g['id'],'description':g['name']+': '+g['explanation'],
                'style':{'width':g['boundingBox']['x2']-g['boundingBox']['x1'],
                         'height':g['boundingBox']['y2']-g['boundingBox']['y1'],
                         'offset':[g['boundingBox']['x1'],g['boundingBox']['y1']]},
                'properties':{'grouping_layer':g['layer']},'children':[]} for g in data['groups']]}


def local_evidence(group,groups,atoms,screenshot,out,native_reference=None):
    out.mkdir(parents=True,exist_ok=False)
    box=box_values(group['boundingBox']);selected=[];ambiguous=[]
    for a in atoms:
        owners=[]
        for g in groups:
            b=box_values(g['boundingBox'])
            if contains_center(b,a['canvas_box']):
                fraction=intersection(b,a['canvas_box'])/area(a['canvas_box'])
                owners.append((g,b,fraction))
        if not owners: continue
        # Explicit visible overlays own their content, then maximize containment.
        owners.sort(key=lambda o:(o[0]['layer']=='overlay',o[2],-area(o[1])),reverse=True)
        owner,b,fraction=owners[0]
        if owner['id']!=group['id']: continue
        if fraction<.5:
            ambiguous.append({'id':a['id'],'reason':'large_cross_region_detection','fraction':fraction});continue
        bb=a['canvas_box']
        selected.append({**a,'group_relative_box':[bb[0]-box[0],bb[1]-box[1],bb[2]-box[0],bb[3]-box[1]],
                         'contained_fraction':round(fraction,4)})
    image,_=load_srgb(screenshot,assume_untagged_srgb=True)
    image.crop(tuple(map(int,box))).save(out/'crop.png')
    evidence={'group_id':group['id'],'canvas_box':box,'crop_size':[int(box[2]-box[0]),int(box[3]-box[1])],
              'coordinate_system':'group_relative_box xyxy local; canvas_box xyxy global; no crop resizing',
              'atoms':selected,'excluded_cross_region_atoms':ambiguous,'all_atom_count':len(atoms),
              'selected_atom_count':len(selected),'crop_sha256':sha(out/'crop.png')}
    if native_reference:
        native=check_native_reference(screenshot,native_reference)
        sx,sy=native.width/image.width,native.height/image.height
        native_box=[math.floor(box[0]*sx),math.floor(box[1]*sy),math.ceil(box[2]*sx),math.ceil(box[3]*sy)]
        native.crop(native_box).save(out/'native-crop.png')
        evidence['native_detail']={'native_box':native_box,'native_page_size':list(native.size),
            'native_pixels_per_canonical_pixel':[sx,sy],
            'native_crop_origin_in_canonical_group':[native_box[0]/sx-box[0],native_box[1]/sy-box[1]],
            'purpose':'Read content only. DSL coordinates stay canonical, never native.',
            'crop_sha256':sha(out/'native-crop.png')}
    write_json(out/'evidence.json',evidence)
    return evidence


def validate_local(children,parent):
    errors=[];warnings=[];seen=set()
    allowed={'container','card','text','button','image','icon'}
    if not isinstance(children,list): return ['LOCAL_CHILDREN_ARRAY'],[]
    def visit(n,size,path):
        if not isinstance(n,dict): errors.append(path+':NODE_OBJECT');return
        if n.get('type') not in allowed: errors.append(path+':NODE_TYPE')
        if not isinstance(n.get('id'),str) or not n['id'] or n['id'] in seen: errors.append(path+':NODE_ID')
        seen.add(n.get('id') if isinstance(n.get('id'),str) else '')
        s=n.get('style',{})
        if not isinstance(s,dict): errors.append(path+':STYLE_OBJECT');return
        w,h=s.get('width'),s.get('height');o=s.get('offset')
        nums=[w,h]+(o if isinstance(o,list) and len(o)==2 else [None,None])
        if not all(isinstance(v,(float,int)) and not isinstance(v,bool) and math.isfinite(v) for v in nums) or w<=0 or h<=0:
            errors.append(path+':LOCAL_GEOMETRY_REQUIRED');return
        x,y=o
        if x< -2 or y< -2 or x+w>size[0]+2 or y+h>size[1]+2:
            warnings.append(path+':CHILD_OUTSIDE_PARENT')
            errors.append(path+':CHILD_OUTSIDE_PARENT:'+json.dumps({'child_xywh':[x,y,w,h],'parent_size':list(size)}))
        sub=n.get('children',[])
        if not isinstance(sub,list): errors.append(path+':CHILDREN_ARRAY');return
        for i,c in enumerate(sub): visit(c,(w,h),path+'/'+str(i))
    for i,n in enumerate(children): visit(n,(parent['style']['width'],parent['style']['height']),str(i))
    return errors,warnings


def namespace_children(children,prefix,*,text_delegate_contract=None):
    result=deepcopy(children)
    if text_delegate_contract is not None:
        from .source_inner_text_box import CONTRACT,label_owners
        if text_delegate_contract!=CONTRACT:raise ValueError('UNKNOWN_TEXT_DELEGATE_NAMESPACE_CONTRACT')
        label_owners(result)
    def visit(n):
        # Group IDs cannot contain ':', so no local ID can collide with a group
        # or another group's namespaced children during recursive attachment.
        n['id']=prefix+'::'+n['id']
        for child in n.get('children',[]): visit(child)
    for n in result: visit(n)
    if text_delegate_contract is not None:
        for n in result:
            props=n.get('properties',{})
            if 'textDelegate' in props:
                props['textDelegate']=prefix+'::'+props['textDelegate']
    return result
