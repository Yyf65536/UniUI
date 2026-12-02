"""Source/render text-anchor diagnostics; never selects outputs or changes gates.

Only exact normalized label matches within source-owned groups are paired.
Missing/unmatched text stays in the denominator and is reported separately;
artwork and unsupported glyph identity are not scored.
"""
import math,statistics,unicodedata
from viewport_v4.common import read
from viewport_v4.live import ocr_evidence

def norm(s):return ''.join(c for c in unicodedata.normalize('NFKC',s) if c.isalnum()).lower()
def union(boxes):return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]
def center(b):return ((b[0]+b[2])/2,(b[1]+b[3])/2)
def compare(entry,rendered):
 src=ocr_evidence(entry);fragments=rendered['diagnostics']['dslTextFragments'];pairs=[];missing=[];used=set()
 for group,texts in src.items():
  for t in texts:
   key=norm(t['text'])
   if not key:continue
   candidates=[]
   for i,f in enumerate(fragments):
    if i in used or not f['id'].startswith(group+'__') or norm(f['text'])!=key or not f['lineBoxes']:continue
    b=union(f['lineBoxes']);sc=center(t['canonical_box']);rc=center(b);dist=math.hypot(sc[0]-rc[0],sc[1]-rc[1]);candidates.append((dist,i,b))
   if not candidates:missing.append({'group':group,'text':t['text'],'source_ocr_id':t['source_ocr_id']});continue
   distance,i,b=min(candidates);used.add(i);x=t['canonical_box'];over=max(0,min(x[2],b[2])-max(x[0],b[0]))*max(0,min(x[3],b[3])-max(x[1],b[1]));area=(x[2]-x[0])*(x[3]-x[1])+(b[2]-b[0])*(b[3]-b[1])-over
   pairs.append({'group':group,'text':t['text'],'node':fragments[i]['id'],'source_box':x,'render_box':b,'center_distance_px':distance,'bbox_iou':over/area if area else None})
 distances=sorted(p['center_distance_px'] for p in pairs)
 return {'matched_labels':len(pairs),'source_ocr_labels':len(pairs)+len(missing),'unmatched_labels':missing,'pairs':pairs,
  'mean_center_distance_px':statistics.mean(distances) if distances else None,
  'p90_center_distance_px':distances[max(0,math.ceil(len(distances)*.9)-1)] if distances else None,
  'scope':'diagnostic on exact text matches; OCR/split-line errors and unmatched labels are not scored as perfect; does not certify all control positions',
  'acceptance_threshold':None,'used_for_output_selection':False}
