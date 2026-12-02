"""Source-only OCR whitespace tokens supported by separated raster ink runs.

Original OCR stays immutable. A separate evidence view partitions a line only
when its token count exactly matches strong horizontal blank separations.
No generated nodes/coordinates or image scores enter the segmentation.
"""
from copy import deepcopy
from pathlib import Path
import math
import numpy as np
from PIL import Image
from viewport_v4.common import sha
from viewport_v4.live import ocr_evidence
from .source_ink import measure,INK_DISTANCE


def partition(image,row):
    tokens=row['text'].split()
    if not 2<=len(tokens)<=8 or not all(t.isalnum() for t in tokens):return None
    raster=measure(image,row['canonical_box'])
    if raster['status']!='measured':return None
    x0,y0,x1,y1=raster['sample_box_xyxy'];pixels=np.asarray(image.crop((x0,y0,x1,y1)).convert('RGB')).astype(np.int16)
    mask=np.max(abs(pixels-np.asarray(raster['perimeter_median_rgb'])),axis=2)>=INK_DISTANCE
    columns=np.flatnonzero(mask.sum(axis=0)>=2)
    if len(columns)<2:return None
    threshold=max(3,math.ceil(raster['contrast_pixel_height']*.5));segments=[];start=int(columns[0]);last=start
    for x in columns[1:]:
        if int(x)-last-1>=threshold:segments.append((start,last+1));start=int(x)
        last=int(x)
    segments.append((start,last+1))
    if len(segments)!=len(tokens):return None
    boxes=[]
    for left,right in segments:
        ys,xs=np.where(mask[:,left:right])
        if right-left<2 or len(ys)<2 or ys.max()-ys.min()+1<raster['contrast_pixel_height']*.5:return None
        boxes.append([x0+left,y0+int(ys.min()),x0+right,y0+int(ys.max())+1])
    return {'tokens':tokens,'boxes':boxes,'source_ocr_id':row['source_ocr_id'],
            'original_text':row['text'],'original_box':row['canonical_box'],
            'minimum_blank_columns':threshold,'raster':raster,'basis':'OCR whitespace and matching source-only ink separations'}


def observe(entry):
    original=ocr_evidence(entry);out=deepcopy(original);proof=[]
    reference=Path(entry['receipt']['reference']);assert sha(reference)==entry['receipt']['reference_sha256']
    with Image.open(reference) as image:
        for gid,rows in original.items():
            replaced=[]
            for row in rows:
                result=partition(image,row)
                if result is None:replaced.append(deepcopy(row));continue
                for index,(text,box) in enumerate(zip(result['tokens'],result['boxes'])):
                    replaced.append({'text':text,'source_ocr_id':f"{row['source_ocr_id']}:token:{index}",
                        'canonical_box':box,'parent_source_ocr_id':row['source_ocr_id'],
                        'note':'Separate prospective source-only token evidence; original OCR row preserved.'})
                proof.append(dict(result,group=gid))
            assert ''.join(''.join(r['text'].split()) for r in replaced)==''.join(''.join(r['text'].split()) for r in rows)
            out[gid]=replaced
    return out,{'partitions':proof,'reference_sha256':sha(reference),'original_ocr_unchanged':True,
                'generated_coordinates_used':False,'limits':'Raster tokens can be ambiguous or include decorations; unmatched lines remain whole.'}
