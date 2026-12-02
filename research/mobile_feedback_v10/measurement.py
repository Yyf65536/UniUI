"""Symmetric source/render OCR geometry, independently captured without scores."""
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import ROOT,save
from .evidence import bind
from mobile_feedback_v2_format.feedback import nodes
from run_blind_eval_twenty import recognize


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
        own=geometry.get(gid,region)
        observed=[x for x in pred if overlap(x['canonical_box'],own)>0]
        evidence[gid]=target;binding=bind(group['root'],observed)
        for ident,value in binding.items():
            if index[ident]['kind']=='text':boxes[ident]=value['source_box'];proof[ident]=value
    e['_feedback_evidence']=evidence;cap['_feedback_boxes']=boxes
    cap['_feedback_ocr_binding']=dict(source=sbind,render=rbind,rendered_node_correspondence=proof,
        source_observations=len(source['observations']),source_valid=len(src),render_observations=len(render['observations']),render_valid=len(pred),
        invalid_evidence_omitted_from_repair_only=True,evaluation_null_policy_unchanged=True)
    receipt=cache/(rbind['image_sha256']+'-BINDING.json')
    if not receipt.exists():save(receipt,cap['_feedback_ocr_binding'])
    return e,cap
