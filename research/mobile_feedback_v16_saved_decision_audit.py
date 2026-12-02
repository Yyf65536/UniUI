"""Supplemental saved-decision replay audit for the fixed20 fresh validation; no API or rerender."""
import json,math,statistics,sys
from pathlib import Path
from copy import deepcopy
from viewport_v4.common import ROOT,read,save,sha,now
from mobile_feedback_v16.measurement import attach
from mobile_feedback_v16.frames import repair as frame_repair
from mobile_feedback_v16.recovery import repair as recovery_repair
from mobile_feedback_v16.repair import axis_repair,surface_repair,spacing_repair,accept
from mobile_feedback_v16.pipeline import compile_checked
from viewport_v8.feedback_v5 import protected

def run(n):
    p=read(n/'PROTOCOL.json');assert all(sha(f)==h for f,h in p['input_bindings'].items())
    sources=read(n/'SOURCES.json');checked=0;accepted=[]
    for page in p['pages']:
        d=n/'pages'/page/'revised-feedback'
        if not (d/'RESULT.json').exists():continue
        r=read(d/'RESULT.json');source=Path(r['source_input']);final=source;entry=sources[page]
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
        assert str(final)==r['folder']
    errors=list(n.glob('pages/*/revised-feedback/*-ERROR.json'))
    result=dict(passed=True,candidate_renders_rechecked=checked,accepted_stages=accepted,
                decision_pages=len(list(n.glob('pages/*/revised-feedback/RESULT.json'))),
                candidate_local_errors=[dict(path=str(f),error=read(f)['error']) for f in errors],
                historical_bindings=len(p['input_bindings']),new_api_calls=0,created=now())
    save(n/'SAVED_DECISION_AUDIT.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='accepted_stages'}))

if __name__=='__main__':run(Path(sys.argv[1]).resolve())
