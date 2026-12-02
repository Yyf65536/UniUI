"""Independent source-text observations and conservative occurrence reconciliation.

The observer receives clean source pixels, not OCR, DSL, outputs or scores.
Witnesses remain model observations, never human ground truth. The reconciler
adds high-confidence missing text and explicitly delegates duplicate button
labels; it never deletes nodes or rewrites existing literal text/geometry.
"""
from copy import deepcopy
import json
import re
import unicodedata

from .chart_geometry import number


def normal(value):
    return ''.join(unicodedata.normalize('NFKC',value).split())


def box(node):
    s=node['style'];return [*s['offset'],s['width'],s['height']]


def intersection(a,b):
    return max(0,min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0]))*max(0,min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1]))


def colocated(a,b):
    # Thin glyph ink and padded line boxes differ; use overlap and vertical
    # center, never text equality alone or a global banned-word list.
    small=min(a[2]*a[3],b[2]*b[3])
    return small>0 and intersection(a,b)/small>=.45 and abs(a[1]+a[3]/2-b[1]-b[3]/2)<=max(a[3],b[3])


def nearby_occurrence(node,item):
    a,b=box(node),item['box'];font=max(node['style'].get('fontSize',12),item['fontSize'])
    return (abs(a[0]+a[2]/2-b[0]-b[2]/2)<=max(12,2*font,.25*max(a[2],b[2]))
            and abs(a[1]+a[3]/2-b[1]-b[3]/2)<=max(font,.6*max(a[3],b[3])))


def validate_witness(data,width,height):
    if not isinstance(data,dict) or set(data)!={'texts'} or not isinstance(data['texts'],list) or len(data['texts'])>160:
        raise ValueError('WITNESS_SCHEMA')
    seen=set()
    for item in data['texts']:
        if not isinstance(item,dict) or set(item)!={'id','text','box','fontSize','fontWeight','color','confidence'}:
            raise ValueError('WITNESS_ITEM_SCHEMA')
        if (not isinstance(item['id'],str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,47}',item['id']) or item['id'] in seen
            or not isinstance(item['text'],str) or not item['text'].strip() or len(item['text'])>300):
            raise ValueError('WITNESS_ID_OR_TEXT')
        seen.add(item['id']);b=item['box']
        if (not isinstance(b,list) or len(b)!=4 or not all(number(v) for v in b) or b[2]<=0 or b[3]<=0):
            raise ValueError('WITNESS_BOX_SCHEMA:'+item['id'])
        if b[0]<-2 or b[1]<-2 or b[0]+b[2]>width+2 or b[1]+b[3]>height+2:
            raise ValueError('WITNESS_BOUNDS:'+json.dumps({'id':item['id'],'xywh':b,
                'x_plus_width':b[0]+b[2],'y_plus_height':b[1]+b[3],
                'allowed_x':[0,width],'allowed_y':[0,height],'tolerance':2}))
        if (not number(item['fontSize']) or item['fontSize']<=0 or str(item['fontWeight']) not in ('normal','bold',*map(str,range(100,1000,100)))
            or not isinstance(item['color'],str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',item['color'])
            or item['confidence'] not in ('high','uncertain')):raise ValueError('WITNESS_STYLE')
    return data


def witness_prompt(width,height):
    return f'''Read ONLY the clean source UI crop. This is independent source transcription, before inspecting any generated DSL/code.
The canonical coordinate canvas is {width} x {height}. A second native-detail image has the same content at higher resolution; use canonical units for all boxes/font sizes.
Scan top to bottom, left to right. Include the first AND last repeated rows, status time, navigation, titles, rating/delivery details, and labels without detector assistance.
Do not assume the first item is clipped: inspect its actual pixels. Transcribe only visible UI text; don't invent hidden content. Exclude text printed inside photographs/illustrations/logos (owned by their artwork), but include separate UI text overlaying photos.
Split adjacent differently colored runs into separate items; keep actual single-line phrases together. One item per visible occurrence, even if the same text occurs elsewhere. Mark unreadable/ambiguous readings uncertain, never guess exact numbers.
Return exactly {{"texts":[{{"id":"t1","text":"literal visible text","box":[x,y,width,height],"fontSize":10,"fontWeight":"400","color":"#111111","confidence":"high"}}]}}.
Each box is canonical GROUP-local xywh; use its actual line box including enough width for the complete text. FontSize is canonical px, not native detail px. Colors are six-digit hex. Weights normal/bold/100..900. Confidence high or uncertain. <=160 items. No other keys, prose, OCR assumptions or off-screen completions.'''


def reconcile(group,data,*,verified_additions=None):
    width,height=group['style']['width'],group['style']['height']
    validate_witness(data,width,height)
    out=deepcopy(group);nodes=out['children'];events=[];used=set()
    original=[n for n in nodes if isinstance(n.get('properties',{}).get('text'),str)]
    for item in data['texts']:
        t=normal(item['text']);b=item['box']
        if item['confidence']!='high':
            events.append({'witness':item['id'],'action':'uncertain_not_applied'});continue
        nearby=[n for n in original if colocated(box(n),b)]
        exact=[n for n in original if normal(n['properties']['text'])==t and n['id'] not in used
               and (colocated(box(n),b) or nearby_occurrence(n,item))]
        buttons=[n for n in exact if n['type']=='button'];labels=[n for n in exact if n['type']=='text']
        if len(buttons)==len(labels)==1:
            button,label=buttons[0],labels[0];bb,lb=box(button),box(label)
            witnesses=[w for w in data['texts'] if normal(w['text'])==t and colocated(w['box'],bb)]
            # The actual label must be inside its button, and independently
            # observed exactly once there. Identical labels elsewhere survive.
            if (len(witnesses)==1 and intersection(bb,lb)>=.9*lb[2]*lb[3]
                and button['properties']['text']==label['properties']['text']):
                button['properties']['textDelegate']=label['id']
                used.update(n['id'] for n in (button,label))
                events.append({'witness':item['id'],'action':'delegate_button_label','button':button['id'],'label':label['id']});continue
        if exact:
            picked=min(exact,key=lambda n:(box(n)[0]+box(n)[2]/2-b[0]-b[2]/2)**2+
                       (box(n)[1]+box(n)[3]/2-b[1]-b[3]/2)**2);used.add(picked['id'])
            events.append({'witness':item['id'],'action':'existing_exact','leaf':picked['id']});continue
        # A witness may split a DSL phrase, or vice versa; don't create another
        # copy because an OCR-style segmentation boundary is different.
        containers=[n for n in nearby if t in normal(n['properties']['text'])]
        pieces=sorted([n for n in nearby if normal(n['properties']['text']) in t],key=lambda n:box(n)[0])
        if containers or (pieces and normal(''.join(n['properties']['text'] for n in pieces))==t):
            events.append({'witness':item['id'],'action':'existing_segmented','leaves':[n['id'] for n in containers or pieces]});continue
        # Overlapping but different text is a conflict, NOT a safe addition.
        # Record it for a separate source-bound correction instead of layering.
        conflicts=[n for n in nearby if intersection(box(n),b)/min(box(n)[2]*box(n)[3],b[2]*b[3])>.7]
        if conflicts:
            events.append({'witness':item['id'],'action':'conflicting_text_review','leaves':[n['id'] for n in conflicts]});continue
        if verified_additions is not None and item['id'] not in verified_additions:
            events.append({'witness':item['id'],'action':'unverified_addition_withheld'});continue
        ident=group['id']+'::witness_'+item['id']
        if any(n['id']==ident for n in nodes):raise ValueError('WITNESS_ADDITION_ID_COLLISION')
        nodes.append({'id':ident,'type':'text','description':'Independent source-only text witness',
            'properties':{'text':item['text'],'textFlow':'single_line' if '\n' not in item['text'] else 'wrap',
                          'sourceWitness':item['id']},
            'style':{'offset':b[:2],'width':b[2],'height':b[3],'fontSize':item['fontSize'],
                     'fontWeight':str(item['fontWeight']),'color':item['color']}})
        events.append({'witness':item['id'],'action':'added_missing_text','leaf':ident})
    return out,{'schema':'independent-source-text-v1','events':events,
        'scope':'Model witness, not ground truth. No existing text/geometry overwritten. Uncertain/conflicting items retained for review.'}
