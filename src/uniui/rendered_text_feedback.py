"""Measured current-render text geometry for feedback, never target truth."""
from collections import Counter
from itertools import combinations
import json
import math


def collisions(diagnostics):
    if diagnostics.get('textGeometryTruncated'):raise ValueError('TRUNCATED_TEXT_CAPTURE')
    counts=Counter();nodes=[]
    for node in diagnostics['textGeometry']:
        text=' '.join(node['text'].split())
        if not text:continue
        counts[text]+=1;key=(text,counts[text])
        if node.get('textTruncated'):raise ValueError('TRUNCATED_TEXT')
        for box in node.get('lineBoxes') or [node['box']]:
            if box[2]>box[0] and box[3]>box[1]:nodes.append((key,box,node.get('ownerTestId')))
    result={}
    for (first,a,owner_a),(second,b,owner_b) in combinations(nodes,2):
        if first==second or (owner_a and owner_a==owner_b and owner_a!='uniui-canvas'):continue
        dx=min(a[2],b[2])-max(a[0],b[0]);dy=min(a[3],b[3])-max(a[1],b[1])
        if dx<=2 or dy<=2:continue
        ratio=dx*dy/min((a[2]-a[0])*(a[3]-a[1]),(b[2]-b[0])*(b[3]-b[1]))
        if ratio<.15:continue
        key=json.dumps(sorted([first,second]),ensure_ascii=False)
        if ratio>result.get(key,{}).get('ratio',-1):
            result[key]={'text_a':first,'text_b':second,'ratio':ratio,'intersection_xywh':[
                max(a[0],b[0]),max(a[1],b[1]),dx,dy]}
    return result


def assess_growth(before,after):
    first,second=collisions(before),collisions(after)
    increases=[v|{'before_ratio':first.get(k,{}).get('ratio',0)} for k,v in second.items()
               if v['ratio']>first.get(k,{}).get('ratio',0)+.05]
    return {'before_pairs':len(first),'after_pairs':len(second),'increases':increases,
            'risk_increased':bool(increases)}


def geometry_feedback(diagnostics,plan=None):
    """Coordinates are explicit; overlap is advisory, not a rollback gate."""
    owners={}
    if plan:
        for leaf in plan['leaves']:
            local,absolute=leaf['local_box'],leaf['global_box']
            owners['uniui-region-'+leaf['key']]={'dsl_node_id':leaf['source_id'],
                'group_id':leaf['group_id'],'group_origin_page_xy':[absolute[0]-local[0],absolute[1]-local[1]],
                'dsl_local_xywh':local,'semantic_item':leaf['node'].get('properties',{}).get('semantic_item')}
    # Reject incomplete/invalid capture before spending an API call.
    risks=collisions(diagnostics);texts=[]
    for index,node in enumerate(diagnostics['textGeometry']):
        if not isinstance(node.get('box'),list) or len(node['box'])!=4 or any(
            not isinstance(v,(float,int)) or isinstance(v,bool) or not math.isfinite(v) for v in node['box']):
            raise ValueError('INVALID_RENDER_TEXT_BOX')
        x1,y1,x2,y2=node['box']
        if x2<x1 or y2<y1:raise ValueError('INVERTED_RENDER_TEXT_BOX')
        texts.append({'render_text_index':index,'text':node['text'],'page_xywh':[x1,y1,x2-x1,y2-y1],
                      'owner':node.get('ownerTestId'),**owners.get(node.get('ownerTestId'),{})})
    return {'schema':'rendered-text-feedback-v1','viewport':diagnostics.get('viewport'),
        'scope':'CURRENT render, not original target. Line-box collisions are risks, not proven ink overlaps. Verify against original image.',
        'coordinate_rule':'All page_xywh is PAGE pixels. DSL leaf offsets are GROUP pixels: subtract group_origin_page_xy once. Never subtract a sibling/card origin.',
        'texts':texts[:200],'total_text_count':len(texts),'text_list_truncated':len(texts)>200,
        'collision_risks':sorted(risks.values(),key=lambda r:-r['ratio'])[:24],
        'total_collision_risks':len(risks),'collision_list_truncated':len(risks)>24}


def feedback_prompt(context):
    return ('\nMEASURED CURRENT RENDER GEOMETRY (advisory, NOT source truth):\n'+
        json.dumps(context,ensure_ascii=False,separators=(',',':'))+
        '\nUse the original image to decide the target, not these current boxes. '
        'Before moving a label, inspect its whole semantic row/column and all adjacent text, not only that label. '
        'Keep distinct source columns distinct; avoid introducing collisions between sibling labels. '
        'For DSL edits subtract only the explicit group origin from desired PAGE coordinates. '
        'Do not treat overlap count as a score, blindly spread already-correct text, delete text, or hide it. '
        'Prefer a few source-supported corrections and leave uncertain regions unchanged.\n')
