"""Measure glyph ink rather than padded OCR boxes for model typography repair.

Arm-neutral, read-only evidence. No font classifier, style patch or score-based
candidate choice. Ambiguous backgrounds, multiline text and borders are skipped.
"""
from collections import Counter
from pathlib import Path
import subprocess
import numpy as np
from PIL import Image
from viewport_v4.common import read, sha
from .intrinsic_diagnostics_v13 import diagnostics as previous


def ink_box(pixels, box):
    height,width=pixels.shape[:2]
    a,b=max(0,int(np.floor(box[0]))),max(0,int(np.floor(box[1])))
    c,d=min(width,int(np.ceil(box[2]))),min(height,int(np.ceil(box[3])))
    if c-a<20 or d-b<6 or d-b>160:return None
    crop=pixels[b:d,a:c].astype(np.int16)
    colors,counts=np.unique(crop.reshape(-1,3),axis=0,return_counts=True)
    top=int(np.argmax(counts));flat=float(counts[top]/((c-a)*(d-b)))
    if flat<.55:return None
    contrast=np.max(np.abs(crop-colors[top]),axis=2)
    if np.max(contrast)<60:return None
    solid=crop[contrast>=.8*np.max(contrast)]
    # Mixed foreground colors often mark a large required-star beside small
    # text, or inline emphasis. One font-size ratio would be misleading.
    if np.mean(np.max(np.abs(solid-np.median(solid,axis=0)),axis=1)>64)>.02:return None
    mask=contrast>32
    ys,xs=np.nonzero(mask)
    if not len(xs):return None
    # A rule/input border is not a text ink-height observation.
    if np.max(mask.mean(axis=1))>.9 or np.max(mask.mean(axis=0))>.95:return None
    left,right,top,bottom=int(xs.min()),int(xs.max())+1,int(ys.min()),int(ys.max())+1
    if right-left<20 or bottom-top<5:return None
    # A foreground touching a crop edge may be truncated or another line.
    if left==0 or right==c-a or top==0 or bottom==d-b:return None
    if mask[top:bottom,left:right].mean()>.6:return None
    return dict(box=[a+left,b+top,a+right,b+bottom],height=bottom-top,width=right-left,
        uniform_background_fraction=flat,background='#'+''.join(f'{int(x):02x}' for x in colors[np.argmax(counts)]))


def additions(case, screenshot, cache, intrinsic):
    source=np.asarray(Image.open(case['entry']['receipt']['reference']).convert('RGB'))
    preview=np.asarray(Image.open(screenshot).convert('RGB'))
    assert source.shape==preview.shape
    sources=read(cache/'DOM_SOURCE.json');measured=read(cache/'DOM_TEXT.json')['rows']
    counts=Counter((r['group'],r['key']) for r in measured)
    homogeneous={(r['group'],r['key']):r['intrinsic']['font_homogeneous_inline_content'] for r in intrinsic['rows']}
    records=[]
    for row in measured:
        if counts[row['group'],row['key']]!=1 or len(row['lines'])!=1:continue
        if not homogeneous.get((row['group'],row['key']),False):continue
        if len(row['key'])<6:continue
        found=[s for s in sources[row['group']] if s['key']==row['key']]
        if len(found)!=1:continue
        line=found[0]
        s=ink_box(source,line['canonical_box'])
        # Range boxes enclose actual text, independent of the element's width.
        box=row['lines'][0];p=ink_box(preview,[box[0]-2,box[1]-2,box[2]+2,box[3]+2])
        if not s or not p:continue
        height_error=p['height']-s['height'];width_error=p['width']-s['width']
        if abs(height_error)<=max(1.5,.15*s['height']) and abs(width_error)<=max(6,.1*s['width']):continue
        try:size=float(row['style']['fontSize'].removesuffix('px'))
        except (ValueError,KeyError):continue
        records.append(dict(group=row['group'],kind='source_glyph_ink_typography',text=line['text'],
            source_ocr_xyxy=line['canonical_box'],source_ink=s,preview_ink=p,
            preview_style=row['style'],preview_ancestor_boxes=row['ancestors'][:4],
            font_size_from_ink_height_ratio=round(size*s['height']/p['height'],2),
            guidance='Both boxes measure visible high-contrast glyph ink against a uniform background, not padded OCR or CSS line boxes. The source ink height and width are typography evidence. The size ratio is only a starting hypothesis for the current family/weight; inspect glyph shape and source spacing before choosing family, weight, fontSize and letterSpacing. Do not increase font size merely to match a padded OCR rectangle. Preserve the containing column and source text; after changing font metrics, reserve the actual line box and align its ink to the source. Do not position individual glyphs or clip text.'))
    return records


def diagnostics(case,screenshot,cache,node):
    result=previous(case,screenshot,cache,node)
    measured=cache/'DOM_INTRINSIC.json';script=Path(__file__).with_name('capture_intrinsic_v13.cjs')
    if not measured.exists():
        subprocess.run([node,str(script),str(screenshot.parent.parent/'index.html'),str(cache/'DOM_SOURCE.json'),str(measured),*map(str,case['entry']['receipt']['canvas'])],check=True,timeout=90)
    extra=additions(case,screenshot,cache,read(measured))
    for row in extra:
        gid=row['group'];result['groups'][gid].insert(0,{k:v for k,v in row.items() if k!='group'})
    result['ink_typography_additions']=extra
    result['ink_typography_bindings']={str(f):sha(f) for f in (Path(__file__).resolve(),script,measured,cache/'DOM_SOURCE.json',cache/'DOM_TEXT.json',Path(screenshot),Path(case['entry']['receipt']['reference']))}
    return result
