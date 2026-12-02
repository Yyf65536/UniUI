"""Source-only group context/ownership partition. No output score is consulted."""
from copy import deepcopy
import math
from viewport_v2.dsl import need

def layout_regions(groups,native_size,canvas,pad=24):
    gs=deepcopy(groups);bands=[]
    for g in gs:
        y1,y2=g['box'][1],g['box'][3]
        band=next((b for b in bands if abs(b['top']-y1)<3 and abs(b['bottom']-y2)<3),None)
        if band:
            band['groups'].append(g);band['top']=min(band['top'],y1);band['bottom']=max(band['bottom'],y2)
        else:bands.append({'top':y1,'bottom':y2,'groups':[g]})
    bands.sort(key=lambda b:b['top'])
    for i,b in enumerate(bands):
        if i:need(b['top']>=bands[i-1]['bottom'],'OVERLAPPING_CORE_BANDS_UNSUPPORTED')
        lower=(bands[i-1]['bottom']+b['top'])/2 if i else 0
        upper=(b['bottom']+bands[i+1]['top'])/2 if i+1<len(bands) else canvas[1]
        # Snap to native pixels, so crop and layout evidence share one transform.
        sy=canvas[1]/native_size[1];sx=canvas[0]/native_size[0]
        nt=max(0,math.ceil(max(lower,b['top']-pad)/sy));nb=min(native_size[1],math.floor(min(upper,b['bottom']+pad)/sy))
        row=sorted(b['groups'],key=lambda g:g['box'][0])
        for j,g in enumerate(row):
            if j:need(g['box'][0]>=row[j-1]['box'][2],'OVERLAPPING_CORES_UNSUPPORTED')
            left=(row[j-1]['box'][2]+g['box'][0])/2 if j else 0
            right=(g['box'][2]+row[j+1]['box'][0])/2 if j+1<len(row) else canvas[0]
            nl=round(left/sx);nr=round(right/sx)
            g['core_box']=g['box'];g['native_core_box']=g['native_box']
            g['native_box']=[nl,nt,nr,nb];g['box']=[nl*sx,nt*sy,nr*sx,nb*sy]
            g['region_rule']='24 canonical px vertical context, clipped at neighboring core midpoints; horizontal ownership partitions viewport'
    return gs

def area(a,b):return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))

def ocr_ownership(texts,groups):
    rows=[]
    for i,t in enumerate(texts):
        box=[t['column_min'],t['row_min'],t['column_max'],t['row_max']]
        scores=sorted([(area(box,g['native_box']),g['id']) for g in groups],reverse=True)
        candidates=[{'group_id':g,'overlap_area':a} for a,g in scores if a>0]
        rows.append({'ocr_index':i,'box':box,'candidates':candidates,'owner':scores[0][1] if scores and scores[0][0]>0 else None,
                     'max_coverage':scores[0][0]/((box[2]-box[0])*(box[3]-box[1])) if scores and (box[2]>box[0] and box[3]>box[1]) else 0})
    return {'rows':rows,'unassigned':[r['ocr_index'] for r in rows if r['owner'] is None],
            'partial':[r['ocr_index'] for r in rows if 0<r['max_coverage']<1],
            'meaning':'coverage diagnostic only; OCR itself may omit or misrecognize visible labels'}
