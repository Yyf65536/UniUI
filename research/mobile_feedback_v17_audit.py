"""Independent replay/provenance and paired arithmetic for offline feedback20."""
import json,math,statistics,sys
from pathlib import Path
from copy import deepcopy
from viewport_v4.common import ROOT,read,save,sha,now
from mobile_feedback_v17.measurement import attach
from mobile_feedback_v17.frames import repair as frame_repair
from mobile_feedback_v17.recovery import repair as recovery_repair
from mobile_feedback_v17.repair import axis_repair,surface_repair,spacing_repair,accept
from mobile_feedback_v17.pipeline import compile_checked
from viewport_v8.feedback_v5 import protected

def run():
    n=ROOT/'outputs/mobile-feedback20-development-v17-20261116';old=ROOT/'outputs/mobile-feedback20-e2e-v16-20261116'
    p=read(n/'PROTOCOL.json');assert all(sha(f)==h for f,h in p['input_bindings'].items())
    sources=read(n/'SOURCES.json');checked=0;accepted=[]
    for page in p['pages']:
        d=n/'pages'/page;r=read(d/'RESULT.json');source=Path(r['source_input']);final=Path(r['backend']);entry=sources[page]
        assert read(source/'local.json')==read(final/'local.json') and read(source/'shallow.json')==read(final/'shallow.json')
        assert compile_checked(read(final/'shallow.json'),read(final/'local.json'),entry)[1]==(final/'GeneratedScreen.tsx').read_text()
        planned={}
        for step in r['steps']:
            assert step['input']==str(final)
            sh,lo=read(final/'shallow.json'),read(final/'local.json');cap=read(final/'render/GeneratedScreen.json');kind=step['stage'];s=sh
            entry,cap=attach(entry,lo,cap,final/'render/GeneratedScreen.png',d/'feedback-ocr')
            if kind=='axis':s,l,proof=axis_repair(sh,lo,entry)
            elif kind=='surface':l,proof=surface_repair(lo,entry)
            elif kind=='frames':l,proof=frame_repair(lo,entry,cap)
            elif kind=='recovery':l,proof=recovery_repair(lo,entry,cap)
            else:
                if kind not in planned:
                    _,planned[kind]=spacing_repair(lo,entry,cap,int(kind[-1]))
                proof=deepcopy(planned[kind]);label=step['label'];ti=int(label.split('-t')[1])-1
                if proof['targets']:
                    target=proof['targets'][ti]
                    proof.update(targets=[target],changes=[op for op in proof['changes'] if op['node']==target['node']])
                from mobile_feedback_v2_format.feedback import nodes
                l=deepcopy(lo);ix=nodes(l)
                for op in proof['changes']:
                    assert ix[op['node']]['style'].get(op['field'])==op['before']
                    ix[op['node']]['style'][op['field']]=op['after']
            expected=read(d/(step['label']+'-PROPOSAL.json'))
            for value in (proof,expected):
                for target in value.get('targets',[]):
                    if 'ids' in target:target['ids']=sorted(target['ids'])
            assert proof==expected
            if 'candidate' in step:
                c=Path(step['candidate']);assert read(c/'local.json')==l and read(c/'shallow.json')==s
                assert compile_checked(s,l,entry)[1]==(c/'GeneratedScreen.tsx').read_text()
                capture=read(c/'render/GeneratedScreen.json');assert capture['typechecked'] and not capture['pageErrors']
                _,after=attach(entry,l,capture,c/'render/GeneratedScreen.png',d/'feedback-ocr')
                a,b=accept(l,entry,cap,after,read(final/'STRONG_GATE.json'),read(c/'STRONG_GATE.json'),proof,kind)
                assert (a,b)==(step['accepted'],step['reason']);checked+=1
                if a:final=c;accepted.append(dict(page=page,stage=kind))
        assert str(final)==r['render_folder']
    rows=read(n/'metrics/RESULTS.json')['rows'];baseline=read(old/'metrics/RESULTS.json')['rows'];ix={(r['page'],r['arm']):r for r in baseline};new={r['page']:r for r in rows}
    assert len(new)==len(rows)==20 and set(new)==set(p['pages']);keys=list(rows[0]['metrics']);assert len(keys)==14
    comparisons={}
    for arm in ['no_visual_feedback','previous_feedback','full']:
        result={}
        for k in keys:
            pairs=[(page,ix[page,arm]['metrics'][k],new[page]['metrics'][k]) for page in p['pages'] if type(ix[page,arm]['metrics'][k]) in (int,float) and type(new[page]['metrics'][k]) in (int,float)]
            a=statistics.fmean(x[1] for x in pairs);b=statistics.fmean(x[2] for x in pairs);delta=[x[2]-x[1] for x in pairs]
            sign=-1 if k in ['lpips_alex_v01','mae_rgb_01','rmse_rgb_01','deltaE2000_pixel_mean','deltaE2000_pixel_p95','matched_center_distance_diagonal'] else 1
            result[k]=dict(n=len(pairs),baseline=a,candidate=b,delta=b-a,relative_delta=(b-a)/a if a else None,
                           improved=sum(v*sign>1e-10 for v in delta),worse=sum(v*sign<-1e-10 for v in delta),unchanged=sum(abs(v)<=1e-10 for v in delta),
                           page_deltas={page:y-x for page,x,y in pairs})
        comparisons[arm]=result
    assert all(r['first_generation_success']==ix[r['page'],'full']['first_generation_success'] for r in rows)
    result=dict(passed=True,pages=20,metrics=14,candidate_renders_rechecked=checked,accepted_stages=accepted,new_api_calls=0,
                historical_bindings=len(p['input_bindings']),comparisons=comparisons,no_automatic_expansion=True,
                first_generation_note='No new generation. Metric rows inherit the original initial generation flags. Original generation flags are inherited; no new first-pass success is claimed.',created=now())
    save(n/'INDEPENDENT_AUDIT.json',result)
    spec=read(n/'STABILITY_GATE.json')
    direction={'ssim_rgb_fullframe_v1':1,'lpips_alex_v01':-1,'text_box_iou_coverage':1,'matched_center_distance_diagonal':-1}
    checks={k:comparisons['full'][k]['delta']*v>=-spec['numeric_tolerance'] for k,v in direction.items()}
    pos=comparisons['no_visual_feedback']['matched_center_distance_diagonal']
    checks['position_improved']=pos['improved']>=spec['position_improved_vs_no_feedback_at_least']
    checks['position_regressions']=pos['worse']<=spec['position_worse_vs_no_feedback_at_most']
    checks['strict_geometry']=sum(read(Path(r['render_folder'])/'STRONG_GATE.json')['geometry_check_passed'] for r in rows)>=spec['strict_geometry_at_least']
    checks['strict_geometry_vs_fresh_v16']=sum(read(Path(r['render_folder'])/'STRONG_GATE.json')['geometry_check_passed'] for r in rows)>=sum(r.get('geometry_pass') is True for r in baseline if r['arm']=='full')
    checks['renders']=len(rows)==spec['render_success_required']
    save(n/'STABILITY_RESULT.json',dict(passed=all(checks.values()),checks=checks,spec_sha256=sha(n/'STABILITY_GATE.json'),created=now()))
    print(json.dumps({a:{k:v for k,v in x.items() if k in ['ssim_rgb_fullframe_v1','lpips_alex_v01','text_box_iou_coverage','matched_center_distance_diagonal']} for a,x in comparisons.items()}))

if __name__=='__main__':run()
