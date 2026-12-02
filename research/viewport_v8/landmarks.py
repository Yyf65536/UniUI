"""Apply source-frozen anchors to either instrumented RN or DSL output."""
import math
from copy import deepcopy
from .text_alignment import compare


def evaluate(entry, gold, rendered, inventory):
    alignment=compare(entry,rendered)
    rows={(r['group'],r['source_ocr_id']):deepcopy(r) for r in alignment['rows']}
    for anchor in gold['labels']:
        row=rows[(anchor['group'],anchor['source_ocr_id'])]
        if anchor.get('reviewed_label_box') is not None:
            row['raw_ocr_source_box']=row['source_box']
            row['source_box']=anchor['reviewed_label_box']
            row['source_box_basis']='source-reviewed text ink excluding adjacent artwork; full OCR table unchanged'
            if row['status']=='matched':
                a=row['actual_box'];b=row['source_box']
                center=math.hypot((a[0]+a[2]-b[0]-b[2])/2,(a[1]+a[3]-b[1]-b[3])/2)
                edge=max(abs(x-y) for x,y in zip(a,b))
                row.update(center_distance_px=center,max_edge_error_px=edge,position_pass=center<=8 and edge<=12)
    selected=[rows[(a['group'],a['source_ocr_id'])] for a in gold['labels']]
    controls=[];dom=rendered['diagnostics'].get('sourceControls')
    by_id={r['id']:r for r in dom or []}
    code={r['id']:r for r in inventory['nodes']}
    for expected in gold['controls']:
        row={'expected':expected,'passed':False,'status':'unmatched','actual_id':None}
        gid=expected['group']
        if dom is None:
            row['status']='missing_control_instrumentation';controls.append(row);continue
        candidates=[]
        if expected['kind']=='Pressable':
            label=rows[(gid,expected['source_ocr_id'])]
            if label['status']=='matched':
                paths=[set([ident]+by_id.get(ident,{}).get('ancestors',[])) for ident in label['nodes']]
                shared=set.intersection(*paths) if paths else set()
                candidates=[ident for ident in shared if code.get(ident,{}).get('kind')=='Pressable'
                            and code[ident]['has_action_handler'] and by_id.get(ident,{}).get('visible')]
                if len(candidates)==1:
                    row.update(actual_id=candidates[0],status='matched',passed=label['position_pass'],
                               position_pass=label['position_pass'],actual_box=by_id[candidates[0]]['box'])
        else:
            candidates=[ident for ident,node in code.items() if ident.startswith(gid+'__') and
                        node['kind']=='TextInput' and node['has_input_handler'] and
                        by_id.get(ident,{}).get('editable') and by_id.get(ident,{}).get('visible')]
            if len(candidates)==1:
                b=by_id[candidates[0]]['box'];s=expected['source_box']
                center=math.hypot((b[0]+b[2]-s[0]-s[2])/2,(b[1]+b[3]-s[1]-s[3])/2)
                edge=max(abs(x-y) for x,y in zip(b,s));passed=center<=8 and edge<=12
                row.update(actual_id=candidates[0],status='matched',passed=passed,
                           actual_box=b,center_distance_px=center,max_edge_error_px=edge)
        if len(candidates)>1:row['status']='ambiguous_multiple_controls'
        controls.append(row)
    return {'label_anchors':selected,'label_passes':sum(r['position_pass'] for r in selected),
            'label_denominator':len(selected),'control_checks':controls,
            'control_passes':sum(r['passed'] for r in controls),'control_denominator':len(controls),
            'anchor_gate_pass':sum(r['position_pass'] for r in selected)>=math.ceil(.8*len(selected))
                              and all(r['passed'] for r in controls),
            'full_ocr':alignment,'visual_acceptance':None,
            'scope':'source-frozen anchor/control spot checks, not exhaustive control recall or business behavior',
            'no_nearest_geometry_matching':True,'same_evaluator_for_all_arms':True}
