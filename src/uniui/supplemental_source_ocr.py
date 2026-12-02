"""Hash-bound supplemental source text for perception, not corrected ground truth.

Keep original detector/grouping manifests immutable. New OCR is a separately
named source modality with explicit occurrence ownership, provenance and limits.
"""
import math
from .grouping import sha,box_values,contains_center,intersection,area


def source_atoms(cache,native_path,canvas):
    if cache['source_sha256']!=sha(native_path):raise ValueError('SUPPLEMENTAL_OCR_SOURCE_HASH')
    from PIL import Image
    with Image.open(native_path) as image:size=list(image.size)
    if cache['source_size']!=size:raise ValueError('SUPPLEMENTAL_OCR_NATIVE_SIZE')
    sx,sy=canvas[0]/size[0],canvas[1]/size[1];atoms=[];rejected=[];seen=set()
    for row in cache['observations']:
        ident=row.get('id');b=row.get('box');confidence=row.get('confidence');text=row.get('text')
        valid=(isinstance(ident,str) and ident and ident not in seen and isinstance(text,str) and text.strip()
            and isinstance(b,list) and len(b)==4 and all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in b)
            and min(b[:2])>=0 and min(b[2:])>0 and b[0]+b[2]<=size[0]+.01 and b[1]+b[3]<=size[1]+.01
            and isinstance(confidence,(int,float)) and not isinstance(confidence,bool) and math.isfinite(confidence) and 0<=confidence<=1)
        if not valid:
            rejected.append({'id':ident,'reason':'invalid_duplicate_or_out_of_bounds_observation'});continue
        seen.add(ident);x,y,w,h=b
        atoms.append({'id':'native_ocr::'+ident,'class':'Text','text':text,
            'canvas_box':[x*sx,y*sy,(x+w)*sx,(y+h)*sy],'ocr_confidence':confidence,
            'source_kind':'native_vision_source_ocr','role':'unknown_ui_or_artwork',
            'geometry_meaning':'approximate text ink/line box, NOT a widget/background box'})
    return atoms,{'native_sha256':cache['source_sha256'],'source_size':size,'canvas_size':list(canvas),
        'accepted':len(atoms),'rejected':rejected,'limits':'Source-only additional OCR; text and boxes may be wrong or refer to artwork. Confidence not calibrated. Never treat absence as absent content or automatic authority to draw.'}


def group_evidence(group,groups,atoms):
    box=box_values(group['boundingBox']);owned=[];foreign=[];ambiguous=[]
    for atom in atoms:
        rect=atom['canvas_box']
        if intersection(box,rect)<=0:continue
        options=[]
        for g in groups:
            bounds=box_values(g['boundingBox'])
            if contains_center(bounds,rect):
                score=(g['layer']=='overlay',round(intersection(bounds,rect)/area(rect),6),-area(bounds))
                options.append((score,g))
        options.sort(key=lambda p:p[0],reverse=True)
        if not options or options[0][0][1]<.5 or (len(options)>1 and options[0][0]==options[1][0]):
            ambiguous.append({'atom':atom,'reason':'no_unique_complete_enough_source_owner'});continue
        owner=options[0][1];entry=dict(atom,owner_group=owner['id'],
            group_relative_box=[rect[0]-box[0],rect[1]-box[1],rect[2]-box[0],rect[3]-box[1]])
        (owned if owner['id']==group['id'] else foreign).append(entry)
    return {'schema':'supplemental-source-ocr-ownership-v1','owned_text_occurrences':owned,
        'visible_foreign_text_occurrences':foreign,'ambiguous_occurrences':ambiguous,
        'limits':'Ownership is occurrence-specific; never globally ban repeated words. Original clean source crop is authoritative. OCR may merge multiple words/colors or describe writing inside a photo; do not turn artwork text into extra UI overlays.'}
