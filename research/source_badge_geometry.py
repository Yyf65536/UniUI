"""Source-only flat colored-label geometry, kept separate from plain text ink.

A label's background and text are different boxes. This prototype emits bounded
rectangle/ink evidence only; later crop verification is required before execution.
No photographs, dense tracing, page IDs, rendered output or scores.
"""
import math
import re
import numpy as np
from scipy.ndimage import label,find_objects,binary_fill_holes


def rgb_color(value):
    if not isinstance(value,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',value):return None
    return np.array([int(value[i:i+2],16) for i in (1,3,5)],dtype=float)


def flat_badge(image,ink,canvas,declared_background):
    background=rgb_color(declared_background)
    if background is None or np.ptp(background)<55:return None,{'reason':'not_supported_opaque_chromatic_badge'}
    x,y,w,h=ink
    if not (5<=w<=160 and 3<=h<=35):return None,{'reason':'unsupported_source_text_extent'}
    sx,sy=image.width/canvas[0],image.height/canvas[1]
    left=max(0,math.floor((x-h)*sx));top=max(0,math.floor((y-h)*sy))
    right=min(image.width,math.ceil((x+w+h)*sx));bottom=min(image.height,math.ceil((y+2*h)*sy))
    pixels=np.asarray(image.convert('RGB'))[top:bottom,left:right].astype(float)
    mask=(np.abs(pixels-background).max(axis=2)<=70)&(np.ptp(pixels,axis=2)>=55)
    labels,_=label(mask,structure=np.ones((3,3)));candidates=[]
    for ident,slices in enumerate(find_objects(labels),1):
        if slices is None:continue
        ys,xs=slices;cw,ch=xs.stop-xs.start,ys.stop-ys.start
        box=[(left+xs.start)/sx,(top+ys.start)/sy,cw/sx,ch/sy]
        bx,by,bw,bh=box
        if not (5<=bw<=180 and 5<=bh<=36 and 1.1<=bw/bh<=18):continue
        # The seed is source text, not the old DSL box. OCR ink may be slightly
        # taller than a badge; require strong horizontal containment + overlap,
        # not falsely equate OCR line height with its background height.
        if bx>x+max(2,w*.08) or bx+bw<x+w-max(2,w*.08):continue
        inter=max(0,min(bx+bw,x+w)-max(bx,x))*max(0,min(by+bh,y+h)-max(by,y))
        if inter/(w*h)<.55:continue
        component=labels[ys,xs]==ident;fill=float(component.mean())
        if fill<.48:continue
        # Reject a region cut off by our search window or a connected complex
        # colored shape. Flat badges have near-full spans on many rows/columns.
        if xs.start==0 or ys.start==0 or xs.stop==pixels.shape[1] or ys.stop==pixels.shape[0]:continue
        # Glyph holes reduce per-column color coverage, especially Chinese
        # strokes. Test the exterior shape after filling *enclosed* holes,
        # rather than treating legitimate white glyphs as missing background.
        filled=binary_fill_holes(component)
        if filled.mean()<.82:continue
        color=np.median(pixels[labels==ident],axis=0)
        residual=np.linalg.norm(pixels[labels==ident]-color,axis=1)
        if float(np.quantile(residual,.8))>25:continue
        # White text on a chromatic background is the only supported initial
        # case. Extract interior light ink; no arbitrary changing of text color.
        patch=pixels[ys,xs]
        interior=(patch.min(axis=2)>225)&(np.ptp(patch,axis=2)<25)
        margin=max(1,int(round(min(sx,sy)*.4)))
        interior[:margin]=False;interior[-margin:]=False;interior[:,:margin]=False;interior[:,-margin:]=False
        iy,ix=np.where(interior)
        if len(ix)<max(8,cw*ch*.03):continue
        if len(ix)>cw*ch*.5:continue
        glyph=[(left+xs.start+int(ix.min()))/sx,(top+ys.start+int(iy.min()))/sy,
            (int(ix.max())-int(ix.min())+1)/sx,(int(iy.max())-int(iy.min())+1)/sy]
        # The extracted ink must correspond to the OCR occurrence, not an
        # unrelated adjacent white icon in the same colored component.
        if abs(glyph[0]+glyph[2]/2-x-w/2)>max(3,w*.2):continue
        candidates.append({'background_box':box,'glyph_box':glyph,'fill_fraction':fill,
            'observed_background':'#'+''.join(f'{round(v):02x}' for v in color),
            'source_crop_native':[left,top,right,bottom]})
    if len(candidates)!=1:return None,{'reason':'no_unique_flat_source_badge','candidates':len(candidates)}
    return candidates[0],{'accepted_geometry_proposal':True,
        'limits':'Source rectangle/white-ink estimate only. Approximate rounded corners not inferred. Requires independent exact source text and blind local verification before applying; not general icon/image tracing.'}
