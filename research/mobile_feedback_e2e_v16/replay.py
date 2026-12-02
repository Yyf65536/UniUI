"""Same fixed feedback stage body as audited offline v16; arbitrary source/root."""
from pathlib import Path
import traceback
from viewport_v4.common import read,save
from mobile_feedback_v16.pipeline import compile_checked
from mobile_feedback_v16.measurement import attach
from mobile_feedback_v16.repair import axis_repair,surface_repair,spacing_repair,accept
from mobile_feedback_v16.frames import repair as frame_repair
from mobile_feedback_v16.recovery import repair as recovery_repair

def replay(source,dest,entry,emitter):
    source,dest=Path(source),Path(dest);dest.mkdir(parents=True,exist_ok=False);final=source
    steps=[]
    for k in ['axis','surface','recovery','frames','spacing1','spacing2','spacing3']:
        shallow,local=read(final/'shallow.json'),read(final/'local.json');capture=read(final/'render/GeneratedScreen.json')
        entry,capture=attach(entry,local,capture,final/'render/GeneratedScreen.png',dest/'feedback-ocr')
        sh=shallow
        if k=='axis':sh,lo,proof=axis_repair(shallow,local,entry)
        elif k=='surface':lo,proof=surface_repair(local,entry)
        elif k=='frames':lo,proof=frame_repair(local,entry,capture)
        elif k=='recovery':lo,proof=recovery_repair(local,entry,capture)
        else:lo,proof=spacing_repair(local,entry,capture,int(k[-1]))
        # A bad target must not discard independent safe targets elsewhere.
        # Targets are disjoint, fixed by source evidence before any candidate score.
        transactions=[proof]
        if k.startswith('spacing') and proof['targets']:
            transactions=[dict(proof,targets=[target],changes=[op for op in proof['changes'] if op['node']==target['node']]) for target in proof['targets']]
        changed_stage=False
        for ti,proposal in enumerate(transactions):
            label=k+('-t'+str(ti+1) if k.startswith('spacing') else '')
            save(dest/(label+'-PROPOSAL.json'),proposal)
            result=dict(stage=k,label=label,input=str(final),changes=len(proposal['changes']),accepted=False)
            if proposal['changes']:
                target=dest/label
                try:
                    if k.startswith('spacing'):
                        from copy import deepcopy
                        from mobile_feedback_v2_format.feedback import nodes
                        lo=deepcopy(read(final/'local.json'));ix=nodes(lo)
                        for op in proposal['changes']:
                            assert ix[op['node']]['style'].get(op['field'])==op['before']
                            ix[op['node']]['style'][op['field']]=op['after']
                        capture=read(final/'render/GeneratedScreen.json')
                        entry,capture=attach(entry,read(final/'local.json'),capture,final/'render/GeneratedScreen.png',dest/'feedback-ocr')
                    compile_checked(sh,lo,entry)
                    emitter(target,sh,lo,entry)
                    _,after=attach(entry,lo,read(target/'render/GeneratedScreen.json'),target/'render/GeneratedScreen.png',dest/'feedback-ocr')
                    good,reason=accept(lo,entry,capture,after,read(final/'STRONG_GATE.json'),read(target/'STRONG_GATE.json'),proposal,k)
                    result.update(accepted=good,reason=reason,candidate=str(target))
                    if good:final=target;changed_stage=True
                except Exception as exc:
                    result.update(reason='CANDIDATE_REJECTED:'+type(exc).__name__+':'+str(exc))
                    save(dest/(label+'-ERROR.json'),dict(error=str(exc),traceback=traceback.format_exc()))
            else:result['reason']='NO_SUPPORTED_CHANGE'
            steps.append(result);save(dest/(label+'-DECISION.json'),result)
        if k.startswith('spacing') and not changed_stage:break
    save(dest/'RESULT.json',dict(folder=str(final),steps=steps,source_input=str(source)))
    return final
