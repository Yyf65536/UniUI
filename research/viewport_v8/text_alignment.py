"""Representation-neutral OCR/DOM text diagnostics, without nearest matching.

Works on instrumented direct RN and compiled DSL equally. It does not certify
artwork or nontext control geometry, and never chooses a generation candidate.
"""
import math,statistics
from collections import Counter
from .source_layout import norm,union
from viewport_v4.live import ocr_evidence

def compare(entry,rendered):
    source=ocr_evidence(entry);fragments=rendered['diagnostics']['dslTextFragments'];rows=[]
    for gid,texts in source.items():
        source_counts=Counter(norm(t['text']) for t in texts)
        fs=[(i,f) for i,f in enumerate(fragments) if f['id'].startswith(gid+'__') and norm(f['text']) and f['lineBoxes']]
        spans={}
        for i in range(len(fs)):
            for j in range(i+1,min(len(fs),i+8)+1):
                segment=fs[i:j];key=norm(''.join(f['text'] for _,f in segment))
                spans.setdefault(key,[]).append(segment)
        group_rows=[]
        for t in texts:
            key=norm(t['text'])
            if not key:continue
            row={'group':gid,'source_ocr_id':t['source_ocr_id'],'text':t['text'],'source_box':t['canonical_box'],
                'actual_box':None,'center_distance_px':None,'max_edge_error_px':None,'position_pass':False}
            candidates=spans.get(key,[])
            if source_counts[key]>1 or len(candidates)>1:row['status']='ambiguous'
            elif not candidates:row['status']='unmatched'
            else:
                segment=candidates[0];row.update(status='candidate',fragment_indices=[i for i,_ in segment],nodes=[f['id'] for _,f in segment],
                    actual_box=union([b for _,f in segment for b in f['lineBoxes']]))
            group_rows.append(row)
        uses=Counter(i for r in group_rows if r['status']=='candidate' for i in r['fragment_indices'])
        for row in group_rows:
            if row['status']=='candidate':
                if any(uses[i]>1 for i in row['fragment_indices']):
                    row.update(status='ambiguous_shared_render_span',actual_box=None)
                else:
                    a=row['actual_box'];b=row['source_box']
                    center=math.hypot((a[0]+a[2]-b[0]-b[2])/2,(a[1]+a[3]-b[1]-b[3])/2)
                    edge=max(abs(x-y) for x,y in zip(a,b));row.update(status='matched',center_distance_px=center,max_edge_error_px=edge,position_pass=center<=8 and edge<=12)
        rows+=group_rows
    matched=[r for r in rows if r['status']=='matched'];distances=[r['center_distance_px'] for r in matched]
    return {'rows':rows,'source_ocr_denominator':len(rows),'matched':len(matched),
        'position_pass_count':sum(r['position_pass'] for r in rows),'mean_center_distance_px':statistics.mean(distances) if distances else None,
        'mean_center_n':len(matched),'missing_or_ambiguous':len(rows)-len(matched),
        'thresholds':{'center_px':8,'max_edge_px':12},'geometric_tie_breaking':False,'used_for_candidate_selection':False,
        'interpretation':'exact unique semantic text-span diagnostics; unmatched includes OCR/segmentation differences and is not automatically missing content; no claim of all component positions or independent human acceptance'}
