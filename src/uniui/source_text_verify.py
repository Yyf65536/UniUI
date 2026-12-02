"""Blind local retranscription gate for proposed source-text additions.

The second observer is not shown the proposed literal, old DSL or any generated
pixels/score. Agreement is supporting evidence, not independent human truth.
"""
import math
from .source_witness import normal
from .chart_geometry import number


def crop_spec(item, group_offset, canvas_size, native_size):
    x,y,w,h=item['box'];gx,gy=group_offset
    pad=max(6,min(16,item['fontSize']))
    cw,ch=canvas_size;nw,nh=native_size;sx,sy=nw/cw,nh/ch
    bounds=[max(0,math.floor((gx+x-pad)*sx)),max(0,math.floor((gy+y-pad)*sy)),
            min(nw,math.ceil((gx+x+w+pad)*sx)),min(nh,math.ceil((gy+y+h+pad)*sy))]
    l,t,r,b=bounds
    if r<=l or b<=t:raise ValueError('VERIFY_EMPTY_CROP')
    region=[((gx+x)*sx-l)/(r-l),((gy+y)*sy-t)/(b-t),w*sx/(r-l),h*sy/(b-t)]
    return {'crop_bounds':bounds,'target_region':region}


def verification_prompt(specs):
    import json
    # specs intentionally contain NO proposed literal or font/color hints.
    return '''Independently transcribe the attached ORIGINAL UI pixel crops. Each image has an opaque ID and an inner target rectangle [x,y,width,height], normalized to that image. Outer pixels are context. Read all actual text occurrences whose centers are within the target rectangle. Do not complete clipped letters or infer labels from app conventions. Use role ui for UI labels (including overlays), artwork for writing printed inside photos/logos, uncertain if ambiguous. Do not report outer-context words as inner text. No expected transcription is supplied.
Return exactly this JSON object: {"items":[{"id":"ID","observations":[{"text":"visible text","box":[0.1,0.2,0.4,0.1],"confidence":"high","role":"ui"}]}]}. Box is normalized xywh of visible text in its crop. Confidence high or uncertain; role ui/artwork/uncertain. If no readable text, observations is empty. Include every ID once; no prose. Preserve actual spaces, punctuation, digits and separate occurrences.
Targets: '''+json.dumps(specs,ensure_ascii=False)


def validate_verification(data, ids):
    if not isinstance(data,dict) or set(data)!={'items'} or not isinstance(data['items'],list):raise ValueError('VERIFY_SCHEMA')
    found=set()
    for item in data['items']:
        if not isinstance(item,dict) or set(item)!={'id','observations'} or item['id'] not in ids or item['id'] in found:
            raise ValueError('VERIFY_IDS')
        found.add(item['id'])
        if not isinstance(item['observations'],list) or len(item['observations'])>32:raise ValueError('VERIFY_OBSERVATIONS')
        for obs in item['observations']:
            if (not isinstance(obs,dict) or set(obs)!={'text','box','confidence','role'} or not isinstance(obs['text'],str)
                or not obs['text'].strip() or len(obs['text'])>300 or obs['confidence'] not in ('high','uncertain')
                or obs['role'] not in ('ui','artwork','uncertain')):raise ValueError('VERIFY_OBSERVATION')
            b=obs['box']
            if (not isinstance(b,list) or len(b)!=4 or not all(number(v) for v in b) or min(b)<0 or b[2]<=0 or b[3]<=0
                or b[0]+b[2]>1.002 or b[1]+b[3]>1.002):raise ValueError('VERIFY_BOX')
    if found!=set(ids):raise ValueError('VERIFY_MISSING_ID')
    return data


def check_addition(proposal, spec, observed):
    x,y,w,h=spec['target_region'];eligible=[]
    for obs in observed['observations']:
        a,b,c,d=obs['box'];cx,cy=a+c/2,b+d/2
        if obs['confidence']=='high' and obs['role']=='ui' and x<=cx<=x+w and y<=cy<=y+h:
            eligible.append(obs)
    literal=normal(proposal['text'])
    exact=[o for o in eligible if normal(o['text'])==literal]
    # Segmentation can differ; require full-string equality, not a substring of
    # a longer neighboring phrase that happens to contain the proposal.
    joined=normal(''.join(o['text'] for o in sorted(eligible,key=lambda o:(round(o['box'][1]/.12),o['box'][0]))))
    accepted=len(exact)==1 or (bool(eligible) and joined==literal)
    return {'accepted':accepted,'reason':'blind_local_agreement' if accepted else 'no_exact_local_ui_agreement',
            'eligible_observations':eligible,'proposed_text':proposal['text'],
            'caveat':'Same-model second observation, not human ground truth; false agreement remains possible.'}


def tight_bounds(spec):
    l,t,r,b=spec['crop_bounds'];x,y,w,h=spec['target_region']
    return [max(l,math.floor(l+x*(r-l))),max(t,math.floor(t+y*(b-t))),
            min(r,math.ceil(l+(x+w)*(r-l))),min(b,math.ceil(t+(y+h)*(b-t)))]


def tight_verification_prompt(ids):
    import json
    return '''Read ONLY actual original-image text. Each ID has TWO images: a tight target crop, then a larger context crop of the same location. The context helps identify UI text versus writing printed inside photos/logos; do NOT transcribe neighboring/context-only text. Transcribe only complete readable text occurrences inside the tight target crop. Do not complete a word using expected app content. If no complete UI text is visible, return empty text or mark uncertain/complete=false. The expected literal is deliberately NOT supplied.
Return exactly this JSON object: {"items":[{"id":"ID","text":"visible target text","confidence":"high","role":"ui","complete":true}]}. Role ui/artwork/uncertain. Confidence high/uncertain. One result per ID, no boxes or inferred geometry, no prose. A UI label overlaying a photo is ui; letters physically printed in a photo/logo are artwork.
IDs: '''+json.dumps(ids)


def validate_tight_verification(data,ids):
    if not isinstance(data,dict) or set(data)!={'items'} or not isinstance(data['items'],list):raise ValueError('TIGHT_VERIFY_SCHEMA')
    found=set()
    for item in data['items']:
        if (not isinstance(item,dict) or set(item)!={'id','text','confidence','role','complete'} or item['id'] not in ids or item['id'] in found
            or not isinstance(item['text'],str) or len(item['text'])>300 or type(item['complete']) is not bool
            or item['role'] not in ('ui','artwork','uncertain') or item['confidence'] not in ('high','uncertain')):raise ValueError('TIGHT_VERIFY_ITEM')
        found.add(item['id'])
    if found!=set(ids):raise ValueError('TIGHT_VERIFY_MISSING_ID')
    return data


def check_tight_addition(proposal,observed):
    accept=(observed['complete'] and observed['confidence']=='high' and observed['role']=='ui'
            and normal(observed['text'])==normal(proposal['text']))
    return {'accepted':accept,'reason':'blind_tight_crop_agreement' if accept else 'no_complete_exact_ui_agreement',
        'proposed_text':proposal['text'],'observation':observed,
        'caveat':'Same-model additional observation, not human ground truth; source-derived box still may be inaccurate.'}
