"""Source-grounded responsibility across explicit base/overlay groups.

Not blanket base masking: suppress a base foreground declaration only when ALL
its explicit text lines have a unique source-supported overlay owner. Surface
buttons additionally need matching, overlapping surfaces. A narrowly supported
flat brand mark can share the verified brand text's owner. Backgrounds/photos,
uncertain ownership and partial multiline matches remain untouched and audited.
"""
from copy import deepcopy
import math
import re
import numpy as np
from scipy.ndimage import label,find_objects,binary_fill_holes

from source_ocr_grounding import normal,occurrences,valid_box
from source_badge_geometry import rgb_color
from uniui.supplemental_source_ocr import source_atoms


def rect(node,offset=(0,0)):
    s=node['style'];return [s['offset'][0]+offset[0],s['offset'][1]+offset[1],s['width'],s['height']]


def overlap(a,b):
    return max(0,min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0]))*max(0,min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1]))


def near(a,b,pad=0):
    return overlap(a,[b[0]-pad,b[1]-pad,b[2]+2*pad,b[3]+2*pad])>0


def colocated_evidence(box,observed,size):
    return (abs(box[0]+box[2]/2-observed[0]-observed[2]/2)<=max(24,observed[2]*.5,2*size)
        and abs(box[1]+box[3]/2-observed[1]-observed[3]/2)<=max(16,2*size))


def source_occurrences(ocr,text,canvas):
    if len(normal(text))!=1:return occurrences(ocr,text,canvas)
    # Single characters are admitted only as COMPLETE recognized source rows,
    # never as substrings of numbers or arbitrary words.
    out=[];sx,sy=canvas[0]/ocr['source_size'][0],canvas[1]/ocr['source_size'][1]
    for row in ocr['observations']:
        if row['confidence']<.5 or normal(row['text'])!=normal(text):continue
        boxes=[c['box'] for c in row['characters']]
        if not boxes or not all(valid_box(b) for b in boxes):continue
        l,t=min(b[0] for b in boxes),min(b[1] for b in boxes)
        r,b=max(b[0]+b[2] for b in boxes),max(b[1]+b[3] for b in boxes)
        if l<0 or t<0 or r>ocr['source_size'][0]+.01 or b>ocr['source_size'][1]+.01:continue
        out.append({'row_id':row['id'],'recognized_line':row['text'],'confidence':row['confidence'],
            'normalized_range':[0,1],'source_box':[l*sx,t*sy,(r-l)*sx,(b-t)*sy]})
    return out


def supported_occurrences(items,ocr,canvas):
    support=[];events=[]
    for item in items:
        if item.get('confidence')!='high':continue
        candidates=[c for c in source_occurrences(ocr,item['text'],canvas)
            if colocated_evidence(c['source_box'],item['box'],item['fontSize'])]
        if len(candidates)==1:support.append({'witness':item['id'],'occurrence':candidates[0]})
        else:events.append({'witness':item['id'],'reason':'no_unique_colocated_source_witness','candidates':len(candidates)})
    return support,events


def source_supported(occurrence,support):
    lo,hi=occurrence['normalized_range']
    return [s for s in support if s['occurrence']['row_id']==occurrence['row_id']
        and s['occurrence']['normalized_range'][0]<=lo and s['occurrence']['normalized_range'][1]>=hi]


def unique_group(occurrence,groups):
    box=occurrence['source_box'];options=[]
    for g in groups:
        r=rect(g);fraction=overlap(box,r)/(box[2]*box[3])
        if fraction>=.85:options.append(((g.get('properties',{}).get('grouping_layer')=='overlay',round(fraction,6),-r[2]*r[3]),g['id']))
    options.sort(reverse=True)
    if not options or (len(options)>1 and options[0][0]==options[1][0]):return None
    return options[0][1]


SURFACE=('backgroundColor','borderWidth','borderColor','borderRadius','opacity')


def decorated(node):
    return any(k in node['style'] or k in node.get('properties',{}) for k in SURFACE)


def compatible_surface(base,owner,base_box,owner_box):
    if not decorated(base):return True
    if base['type']!='button' or owner['type']!='button' or not decorated(owner):return False
    if normal(base['properties']['text'])!=normal(owner['properties']['text']):return False
    if overlap(base_box,owner_box)/min(base_box[2]*base_box[3],owner_box[2]*owner_box[3])<.65:return False
    value=lambda n,k:n['style'].get(k,n.get('properties',{}).get(k))
    a,b=value(base,'backgroundColor'),value(owner,'backgroundColor')
    if a!=b:
        x,y=rgb_color(a),rgb_color(b)
        if x is None or y is None or np.max(np.abs(x-y))>50:return False
    if value(base,'opacity')!=value(owner,'opacity'):return False
    return True


def flat_brand_mark(native,canvas,group,color):
    rgb=rgb_color(color)
    if rgb is None or np.ptp(rgb)<55:return None,{'reason':'no_flat_chromatic_brand_surface'}
    x,y,w,h=rect(group);sx,sy=native.width/canvas[0],native.height/canvas[1]
    crop=[math.floor(x*sx),math.floor(y*sy),math.ceil((x+w)*sx),math.ceil((y+h)*sy)]
    pixels=np.asarray(native.convert('RGB'))[crop[1]:crop[3],crop[0]:crop[2]].astype(float)
    mask=(np.abs(pixels-rgb).max(axis=2)<=65)&(np.ptp(pixels,axis=2)>=55)
    labels,_=label(mask,np.ones((3,3)));candidates=[]
    for ident,sl in enumerate(find_objects(labels),1):
        if sl is None:continue
        ys,xs=sl;ww,hh=(xs.stop-xs.start)/sx,(ys.stop-ys.start)/sy
        if not (12<=ww<=80 and 12<=hh<=80 and .6<=ww/hh<=1.7):continue
        if xs.start==0 or ys.start==0 or xs.stop==pixels.shape[1] or ys.stop==pixels.shape[0]:continue
        member=labels[sl]==ident
        if member.mean()<.45 or binary_fill_holes(member).mean()<.8:continue
        colors=pixels[sl][member];median=np.median(colors,axis=0)
        if np.quantile(np.linalg.norm(colors-median,axis=1),.8)>25:continue
        candidates.append({'source_box':[(crop[0]+xs.start)/sx,(crop[1]+ys.start)/sy,ww,hh],
            'fill':float(member.mean()),'flat_color':'#'+''.join(f'{round(v):02x}' for v in median)})
    if len(candidates)!=1:return None,{'reason':'no_unique_compact_source_brand_mark','candidates':len(candidates)}
    return candidates[0],{'source_crop':crop,'policy':'One compact flat-colored component in an already declared brand overlay; not general icon recognition or photo tracing.'}


def is_brand(node):
    words=set(re.findall(r'[a-z]+',str(node.get('properties',{}).get('semantic_item','')).lower()))
    return bool(words & {'brand','branding','logo'})


def source_surface_button(base,node,overlays,groups,items,native,canvas):
    """Narrow no-OCR fallback for two explicit identical colored controls.

    The independent source witness supplies the label occurrence; the measured
    unique flat surface confirms one physical control. This does NOT correct an
    OCR transcription or use its wrong glyph as the generated text.
    """
    if node['type']!='button' or not decorated(node):return []
    text=normal(node['properties']['text']);bb=rect(node,base['style']['offset']);options=[]
    sx,sy=native.width/canvas[0],native.height/canvas[1]
    for group in overlays:
        if not near(bb,rect(group),8):continue
        x,y,w,h=rect(group);crop=[max(0,math.floor((x-8)*sx)),max(0,math.floor((y-8)*sy)),
            min(native.width,math.ceil((x+w+8)*sx)),min(native.height,math.ceil((y+h+8)*sy))]
        pixels=np.asarray(native.convert('RGB'))[crop[1]:crop[3],crop[0]:crop[2]].astype(float)
        for leaf in group['children']:
            if leaf['type']!='button' or normal(leaf.get('properties',{}).get('text',''))!=text or leaf.get('properties',{}).get('textDelegate'):continue
            ob=rect(leaf,group['style']['offset'])
            if not compatible_surface(node,leaf,bb,ob):continue
            color=rgb_color(leaf['style'].get('backgroundColor',leaf.get('properties',{}).get('backgroundColor')))
            if color is None or np.ptp(color)<55:continue
            witnesses=[i for i in items if i.get('confidence')=='high' and normal(i['text'])==text
                and overlap(i['box'],ob)/(i['box'][2]*i['box'][3])>=.7
                and unique_group({'source_box':i['box']},groups)==group['id']]
            if len(witnesses)!=1:continue
            mask=(np.abs(pixels-color).max(axis=2)<=65)&(np.ptp(pixels,axis=2)>=55)
            labels,_=label(mask,np.ones((3,3)));matches=[]
            for ident,sl in enumerate(find_objects(labels),1):
                if sl is None:continue
                ys,xs=sl;box=[(crop[0]+xs.start)/sx,(crop[1]+ys.start)/sy,(xs.stop-xs.start)/sx,(ys.stop-ys.start)/sy]
                if not (20<=box[2]<=canvas[0] and 10<=box[3]<=80 and box[2]/box[3]>=1.4):continue
                if xs.start==0 or ys.start==0 or xs.stop==pixels.shape[1] or ys.stop==pixels.shape[0]:continue
                member=labels[sl]==ident
                if member.mean()<.55 or binary_fill_holes(member).mean()<.85:continue
                colors=pixels[sl][member];median=np.median(colors,axis=0)
                if np.quantile(np.linalg.norm(colors-median,axis=1),.8)>25:continue
                if any(overlap(box,b)/min(box[2]*box[3],b[2]*b[3])<.65 for b in (bb,ob)):continue
                witness=witnesses[0];ib=witness['box']
                if overlap(box,ib)/(ib[2]*ib[3])<.7:continue
                # Require a genuine light-ink interior, not a featureless panel.
                patch=pixels[sl];light=(patch.min(axis=2)>225)&(np.ptp(patch,axis=2)<25)
                margin=max(1,round(min(sx,sy)));light[:margin]=False;light[-margin:]=False;light[:,:margin]=False;light[:,-margin:]=False
                fraction=float(light.mean())
                if not .004<=fraction<=.4:continue
                matches.append({'box':box,'color':'#'+''.join(f'{round(v):02x}' for v in median),
                    'source_crop':crop,'light_ink_fraction':fraction,'independent_witness':witness})
            if len(matches)==1:options.append({'group':group['id'],'node':leaf['id'],'source_surface':matches[0],
                'reason':'one_measured_flat_control_and_one_independent_exact_label_witness',
                'limits':'No confident matching OCR literal; no transcript or font geometry correction inferred. Existing identical labels retained once.'})
    return options


def reconcile_layer_ownership(dsl,ocr,native_path,canvas,items,native):
    _,binding=source_atoms(ocr,native_path,canvas)
    support,witness_abstentions=supported_occurrences(items,ocr,canvas)
    groups=dsl['children'];overlays=[g for g in groups if g.get('properties',{}).get('grouping_layer')=='overlay']
    changes=[];abstentions=[];removed=set();brand_links=set()
    for base in groups:
        if base.get('properties',{}).get('grouping_layer')!='base':continue
        delegated_targets={n.get('properties',{}).get('textDelegate') for n in base['children']}
        for node in base['children']:
            text=node.get('properties',{}).get('text')
            if not isinstance(text,str) or not text.strip() or node['type'] not in ('text','button'):continue
            if node['properties'].get('textDelegate') or node['id'] in delegated_targets:continue
            lines=[normal(line) for line in text.split('\n') if normal(line)]
            bb=rect(node,base['style']['offset']);proof=[];failed=False
            for line in lines:
                options=[]
                for occurrence in source_occurrences(ocr,line,canvas):
                    supporting=source_supported(occurrence,support)
                    if not supporting:continue
                    owner_id=unique_group(occurrence,groups)
                    for group in overlays:
                        if group['id']!=owner_id or not near(bb,rect(group),8):continue
                        for leaf in group['children']:
                            literal=normal(leaf.get('properties',{}).get('text',''))
                            if not literal or literal.count(line)!=1 or leaf.get('properties',{}).get('textDelegate'):continue
                            ob=rect(leaf,group['style']['offset']);fs=leaf['style'].get('fontSize',12)
                            if not near(occurrence['source_box'],ob,max(8,fs)):continue
                            if not compatible_surface(node,leaf,bb,ob):continue
                            options.append({'group':group['id'],'node':leaf['id'],'literal':literal,
                                'occurrence':occurrence,'independent_support':supporting})
                if len(options)!=1:
                    abstentions.append({'group':base['id'],'node':node['id'],'line':line,
                        'reason':'no_unique_complete_overlay_owner','candidates':len(options)});failed=True;break
                proof.append(options[0])
            if failed or not proof:
                fallback=(source_surface_button(base,node,overlays,groups,items,native,canvas)
                    if len(lines)==1 and not source_occurrences(ocr,lines[0],canvas) else [])
                if len(fallback)!=1:continue
                proof=fallback
            # A decorated button cannot be split across independent surfaces.
            if decorated(node) and len({(p['group'],p['node']) for p in proof})!=1:continue
            removed.add((base['id'],node['id']))
            changes.append({'kind':'foreground_text_or_control','base_group':base['id'],'suppressed':deepcopy(node),
                'owners':proof,'reason':'all_explicit_lines_independently_source_supported_in_unique_overlay_owner'})
            if is_brand(node) and len({p['group'] for p in proof})==1:brand_links.add((base['id'],proof[0]['group']))
    lookup={g['id']:g for g in groups}
    for base_id,owner_id in sorted(brand_links):
        base,owner=lookup[base_id],lookup[owner_id]
        def graphic(n):
            return (n['type'] in ('icon','image') and is_brand(n) and not n.get('properties',{}).get('chartGeometry')
                and n.get('properties',{}).get('scaleType')!='crop' and max(n['style']['width'],n['style']['height'])<=80)
        candidates=[n for n in base['children'] if graphic(n) and near(rect(n,base['style']['offset']),rect(owner))]
        targets=[n for n in owner['children'] if graphic(n)]
        if len(candidates)!=1 or len(targets)!=1:
            abstentions.append({'group':base_id,'owner':owner_id,'reason':'ambiguous_brand_graphics'});continue
        source=candidates[0];target=targets[0];color=target['style'].get('backgroundColor',target.get('properties',{}).get('backgroundColor'))
        measured,audit=flat_brand_mark(native,canvas,owner,color)
        target_box=rect(target,owner['style']['offset'])
        if measured is None or overlap(measured['source_box'],target_box)/(measured['source_box'][2]*measured['source_box'][3])<.6:
            abstentions.append({'group':base_id,'node':source['id'],'reason':'source_brand_shape_not_supported','measurement':audit});continue
        removed.add((base_id,source['id']))
        changes.append({'kind':'compact_brand_mark','base_group':base_id,'suppressed':deepcopy(source),
            'owner':{'group':owner_id,'node':target['id']},'source_mark':measured,'measurement':audit,
            'reason':'verified_brand_text_owner_plus_one_flat_compact_source_mark_and_one_declared_peer'})
    out=deepcopy(dsl)
    for group in out['children']:group['children']=[n for n in group['children'] if (group['id'],n['id']) not in removed]
    return out,{'schema':'source-base-overlay-responsibility-v1','source_binding':binding,'changes':changes,
        'abstentions':abstentions,'witness_abstentions':witness_abstentions,
        'policy':'Only source-supported base foreground with explicit overlay owner; all original declarations retained here. No group masking, background erasure, content addition, source embedding or pixel-score feedback. Retained nodes/styles/art stay unchanged. Photos and ambiguous icons preserved.'}
