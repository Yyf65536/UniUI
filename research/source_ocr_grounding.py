"""Experimental source-coordinate grounding; not used by the active batch.

Match an independent source transcription to unprompted local OCR. No generated
DSL/code/image or metric input. OCR geometry is approximate evidence and must be
checked on source crops, not promoted to exact/human ground truth.
"""
from copy import deepcopy
import math
import unicodedata


def normalized_map(characters):
    text=[];indices=[]
    for i,char in enumerate(characters):
        for c in unicodedata.normalize('NFKC',char['text']):
            if not c.isspace():text.append(c);indices.append(i)
    return ''.join(text),indices


def normal(text):
    return ''.join(unicodedata.normalize('NFKC',text).split())


def valid_box(box):
    return (isinstance(box,list) and len(box)==4 and all(isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) for x in box)
            and box[2]>0 and box[3]>0)


def occurrences(ocr,literal,canvas,*,min_confidence=.5):
    target=normal(literal);result=[]
    if len(target)<2:return result
    nw,nh=ocr['source_size'];sx,sy=canvas[0]/nw,canvas[1]/nh
    for row in ocr['observations']:
        if row['confidence']<min_confidence:continue
        characters=row['characters'];text,mapping=normalized_map(characters)
        if text!=normal(row['text']):continue
        start=0
        while True:
            index=text.find(target,start)
            if index<0:break
            end=index+len(target);start=index+1
            ascii_word=lambda c:c.isascii() and c.isalnum()
            if ((index>0 and ascii_word(target[0]) and ascii_word(text[index-1]))
                or (end<len(text) and ascii_word(target[-1]) and ascii_word(text[end]))):continue
            boxes=[characters[i]['box'] for i in sorted(set(mapping[index:end]))]
            if not boxes or not all(valid_box(b) for b in boxes):continue
            if len(boxes)>1 and len({tuple(b) for b in boxes})==1 and target!=text:continue
            left,top=min(b[0] for b in boxes),min(b[1] for b in boxes)
            right,bottom=max(b[0]+b[2] for b in boxes),max(b[1]+b[3] for b in boxes)
            if left<0 or top<0 or right>nw+.01 or bottom>nh+.01:continue
            result.append({'row_id':row['id'],'recognized_line':row['text'],'confidence':row['confidence'],
                'normalized_range':[index,end],'source_box':[left*sx,top*sy,(right-left)*sx,(bottom-top)*sy]})
    return result


def locate(item,offset,allowed_box,ocr,canvas,*,identity_contract=None,source_items=None):
    if identity_contract is not None:
        from uniui.source_occurrence_identity import select_for_contract
        occurrence,proof=select_for_contract(identity_contract,item['text'],allowed_box,ocr,canvas,source_items)
        return occurrence,{'action':'located' if occurrence else 'abstain',
            'reason':proof['reason'],'source_identity':proof,
            'source_ocr':occurrence,
            'observed_box_global':[item['box'][0]+offset[0],item['box'][1]+offset[1],*item['box'][2:]]}
    matches=occurrences(ocr,item['text'],canvas);x,y,w,h=allowed_box
    matches=[m for m in matches if x<=m['source_box'][0]+m['source_box'][2]/2<=x+w
        and y<=m['source_box'][1]+m['source_box'][3]/2<=y+h]
    if len(matches)>1:
        b=item['box'];cx,cy=b[0]+offset[0]+b[2]/2,b[1]+offset[1]+b[3]/2
        nearby=[m for m in matches if abs(m['source_box'][0]+m['source_box'][2]/2-cx)<=max(24,2*item['fontSize'])
            and abs(m['source_box'][1]+m['source_box'][3]/2-cy)<=max(12,1.5*item['fontSize'])]
        matches=nearby
    if len(matches)!=1:return None,{'action':'abstain','reason':'no_unique_source_ocr_occurrence','remaining':len(matches)}
    return matches[0],{'action':'located','source_ocr':matches[0],
        'observed_box_global':[item['box'][0]+offset[0],item['box'][1]+offset[1],*item['box'][2:]],
        'caveat':'OCR confidence is not calibrated human certainty. Character geometry approximate; source crop verification required.'}


def grounded_observations(items,offset,allowed_box,ocr,canvas,probe,*,identity_contract=None,source_items=None):
    """Retain literals/colors/weights; use source ink + actual runtime font metrics.

    Single-call-site batch font probe, no rendered-page score. This does not scale
    entire screenshots or assume all columns share one affine coordinate error.
    """
    out=deepcopy(items);audits=[];located={};specs=[]
    for i,item in enumerate(items):
        occurrence,audit=locate(item,offset,allowed_box,ocr,canvas,
            **({'identity_contract':identity_contract,'source_items':source_items} if identity_contract else {}));audits.append({'id':item['id'],**audit})
        if occurrence is None:continue
        located[i]=occurrence
        specs.append({'id':item['id'],'text':item['text'],'size':item['fontSize'],
            'weight':str(item['fontWeight']),'line_height':item['fontSize']*1.2})
    before=probe(specs);adjusted=[]
    for i,occurrence in located.items():
        item=out[i];m=before.get(item['id']);ink=occurrence['source_box']
        if not m:continue
        width=m['left']+m['right'];height=m['ascent']+m['descent']
        if min(width,height)<=0:continue
        ratio=ink[2]/width
        if .65<=ratio<=1.5 and .65<=height*ratio/ink[3]<=1.5:
            item['fontSize']=round(item['fontSize']*ratio,3)
        adjusted.append({'id':item['id'],'text':item['text'],'size':item['fontSize'],
            'weight':str(item['fontWeight']),'line_height':item['fontSize']*1.2})
    measured=probe(adjusted)
    for i,occurrence in located.items():
        item=out[i];m=measured.get(item['id']);ink=occurrence['source_box']
        if not m:
            out[i]=deepcopy(items[i]);audits[i].update(action='abstain',reason='font_probe_unavailable');continue
        x=ink[0]+m['left']-offset[0]
        y=(2*ink[1]+ink[3]+m['ascent']-m['descent'])/2-m['baseline']-offset[1]
        width=max(m['advance'],m['left']+m['right'],ink[2])+1
        height=max(item['fontSize']*1.2,ink[3])
        ax,ay,aw,ah=allowed_box
        if x+offset[0]<ax-2 or y+offset[1]<ay-2 or x+offset[0]+width>ax+aw+2 or y+offset[1]+height>ay+ah+2:
            out[i]=deepcopy(items[i]);audits[i].update(action='abstain',reason='corrected_line_outside_owner');continue
        item['box']=[round(v,6) for v in (x,y,width,height)]
        audits[i].update(action='grounded_source_line',before=items[i],after=deepcopy(item),runtime_ink=m)
    return out,audits
