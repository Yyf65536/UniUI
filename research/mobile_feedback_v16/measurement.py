"""Symmetric source/render OCR geometry, independently captured without scores."""
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import ROOT,save
from .evidence import bind
from mobile_feedback_v2_format.feedback import nodes, text_boxes, descendants
from viewport_v8.source_layout import union
from run_blind_eval_twenty import recognize
from PIL import Image
import math,hashlib


def unchanged(before,after,ident):
    a=before.get('_text_pixel_fingerprints',{}).get(ident)
    b=after.get('_text_pixel_fingerprints',{}).get(ident)
    return bool(a and a==b)


def records(raw):
    w,h=raw['canvas'];out=[]
    for x in raw['observations']:
        a,b,c,d=x['box'];box=[a,b,a+c,b+d]
        # Never clamp invalid evidence or turn it into a fabricated anchor.
        if c<=0 or d<=0 or a<0 or b<0 or a+c>w or b+d>h:continue
        out.append(dict(text=x['text'],canonical_box=box,source_ocr_id=x['id']))
    return out


def overlap(a,b):
    return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))


def attach(entry,local,capture,image,cache):
    cache=Path(cache);cache.mkdir(parents=True,exist_ok=True)
    binary=ROOT/'.local/evaluation-vision-ocr-v1'
    source,sbind=recognize(Path(entry['receipt']['reference']),cache,binary)
    render,rbind=recognize(Path(image),cache,binary)
    src,pred=records(source),records(render);e=deepcopy(entry);cap=deepcopy(capture)
    regions={g['id']:g['box'] for g in entry['preflight']['groups']}
    geometry={x['id']:x['box'] for x in capture['diagnostics']['dslGeometry']}
    evidence={};boxes={};proof={};index=nodes(local)
    for group in local['locals']:
        gid=group['group_id'];region=regions[gid]
        target=[x for x in src if overlap(x['canonical_box'],region)>.8*(x['canonical_box'][2]-x['canonical_box'][0])*(x['canonical_box'][3]-x['canonical_box'][1])]
        # Observe the actual subtree, including existing overflow. Restricting
        # OCR to the expected region hid precisely the labels needing repair.
        dom=text_boxes(capture);ids=descendants(group['root'])
        own=union([geometry.get(gid,region)]+[box for ident,box in dom.items() if ident in ids])
        observed=[x for x in pred if overlap(x['canonical_box'],own)>0]
        evidence[gid]=target;binding=bind(group['root'],observed)
        for ident,value in binding.items():
            if index[ident]['kind']=='text':boxes[ident]=value['source_box'];proof[ident]=value
    e['_feedback_evidence']=evidence;cap['_feedback_boxes']=boxes
    # Full-image OCR segmentation may jitter when another part of the image
    # changes. Byte-identical text pixels at identical DOM coordinates cannot
    # constitute an actual text regression or a gain.
    cap['_text_pixel_fingerprints']={}
    with Image.open(image) as im:
        im=im.convert('RGB');w,h=im.size
        for ident,box in text_boxes(capture).items():
            bounds=[max(0,math.floor(box[0])-2),max(0,math.floor(box[1])-2),min(w,math.ceil(box[2])+2),min(h,math.ceil(box[3])+2)]
            if bounds[2]>bounds[0] and bounds[3]>bounds[1]:
                cap['_text_pixel_fingerprints'][ident]=dict(dom=box,bounds=bounds,sha256=hashlib.sha256(im.crop(bounds).tobytes()).hexdigest())
    cap['_feedback_ocr_binding']=dict(source=sbind,render=rbind,rendered_node_correspondence=proof,
        source_observations=len(source['observations']),source_valid=len(src),render_observations=len(render['observations']),render_valid=len(pred),
        invalid_evidence_omitted_from_repair_only=True,evaluation_null_policy_unchanged=True)
    receipt=cache/(rbind['image_sha256']+'-BINDING.json')
    if not receipt.exists():save(receipt,cap['_feedback_ocr_binding'])
    return e,cap
