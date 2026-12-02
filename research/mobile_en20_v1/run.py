"""Bounded five-arm Mobile pilot; API outputs and original artifacts are retained."""
import fcntl,json,os,traceback
from pathlib import Path
from .common import ROOT,N,MODEL,read,save,sha,now
from .group import Client
from .data import prepare,ARMS
from mobile_paper20_v1.engine import NamedClient,generate_dsl,measure,available,visual_dsl,code_attempt
from mobile_paper20_v1.prompts import baseline,feedback
from paper_pipeline_v1_1.render import Emitter
from paper_pipeline_v1_1.pipeline import adapt
from viewport_v8.feedback_v6 import replay
from viewport_v8.feedback_v5 import protected
from viewport_v3_live.client import StopRun,TerminalBatch
from viewport_v3.errors import ContractError

def outcome(folder,result,first,**extra):
    good=available(result)
    return dict(status='success' if good else 'failed',render_folder=str(folder) if good else None,metrics=None,first_generation_success=bool(first),typechecked=result.get('typechecked',False),geometry_pass=result.get('geometry_pass'),code_admissible=result.get('code_admissible'),error=None if good else result.get('errors',result['status']),**extra)

def source_adapt(source,dest,entry,emitter):
    receipt=dest/'RESULT.json'
    if receipt.exists():return Path(read(receipt)['folder'])
    dest.mkdir(parents=True,exist_ok=True)
    sh,lo=read(source/'shallow.json'),read(source/'local.json');s,l,proof=adapt(sh,lo,entry)
    save(dest/'PROOF.json',proof);folder=source
    if (s,l)!=(sh,lo):
        folder=dest/'adapted';emitter(folder,s,l,entry)
    save(receipt,dict(folder=str(folder),source=str(source),source_shallow_sha256=sha(source/'shallow.json'),source_local_sha256=sha(source/'local.json')))
    return folder

def full_replay(source,dest,entry,emitter):
    receipt=dest/'FINAL.json'
    if receipt.exists():return Path(read(receipt)['folder'])
    dest.mkdir(parents=True,exist_ok=True)
    final,_=replay(source,dest/'layout',entry,emit=emitter)
    assert protected(read(final/'local.json'))==protected(read(source/'local.json'))
    save(receipt,dict(folder=str(final),protected_content_preserved=True));return final

def run():
    prepare()
    with (N/'generation-process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        protocol=read(N/'PROTOCOL.json');assert sha(N/'PROTOCOL.json')==read(N/'PROTOCOL_BINDING.json')['sha256']
        sources=read(N/'SOURCES.json');status=read(N/'SOURCE_STATUS.json');evidence=read(N/'SOURCE_ADVANCES.json');raw=read(N/'RAW_PERCEPTION.json');gold=read(N/'SOURCE_GOLD.json')
        rows=read(N/'MATRIX.json');index={(r['page'],r['arm']):r for r in rows};client=Client(N/'generation-client',MODEL,N/'PROTOCOL.json')
        def commit(p,a,value):index[p,a].update(value);save(N/'MATRIX.json',rows)
        def progress(p,a):
            save(N/'PROGRESS.json',dict(status='running',pid=os.getpid(),page=p,arm=a,closed_rows=sum(r['status']!='not_run' for r in rows),updated=now()));print(p,a,flush=True)
        try:
            for p in protocol['pages']:
                e=sources[p];emitter=Emitter(gold[p],N/'expo',port=8391)
                if index[p,'full']['status']=='not_run':
                    progress(p,'structured');cell=N/'structured'/p;c=NamedClient(client,'structured')
                    if status[p]['status']!='success':
                        for a in ('no_visual_feedback','full'):commit(p,a,dict(status='failed',error=status[p],failure_phase='source_preparation',first_generation_success=False))
                    else:
                        try:
                            gen=generate_dsl(c,MODEL,p,e,evidence[p],e,cell/'initial',True)
                            initial=measure(cell/'initial',e,emitter,True)
                            first=gen['all_stages_first'] and available(initial)
                            if not available(initial):raise TerminalBatch('INITIAL_RENDER_FAILED')
                            nv=source_adapt(cell/'initial',cell/'no-feedback-adaptation',e,emitter)
                            commit(p,'no_visual_feedback',outcome(nv,read(nv/'evaluation/RESULT.json'),first,structural_corrections=gen['structural_corrections']))
                            visual=visual_dsl(c,MODEL,p,e,evidence[p],e,cell/'initial',cell/'visual',True,emitter)
                            adapted=source_adapt(Path(visual['folder']),cell/'full-adaptation',e,emitter)
                            final=full_replay(adapted,cell/'full-replay',e,emitter)
                            commit(p,'full',outcome(final,read(final/'evaluation/RESULT.json'),first,structural_corrections=gen['structural_corrections'],feedback_accepted=visual.get('feedback_accepted')))
                        except (TerminalBatch,ContractError) as exc:
                            for a in ('no_visual_feedback','full'):
                                if index[p,a]['status']=='not_run':commit(p,a,dict(status='failed',error=str(exc),failure_phase='structured_generation_or_compile',first_generation_success=False))
                            save(cell/'TERMINAL.json',dict(error=str(exc),type=type(exc).__name__))
                for arm,with_raw in [('image_only',False),('raw_perception',True)]:
                    if index[p,arm]['status']!='not_run':continue
                    progress(p,arm);body,bindings=baseline(MODEL,e,raw[p],with_raw);c=NamedClient(client,arm);dest=N/arm/p/'initial'
                    try:
                        attempt=code_attempt(c,p,'initial',body,bindings,dest,e,emitter)
                        commit(p,arm,outcome(dest,attempt,available(attempt)))
                    except TerminalBatch as exc:commit(p,arm,dict(status='failed',error=str(exc),failure_phase='provider_output_length_ceiling',first_generation_success=False))
                arm='raw_perception_budget'
                if index[p,arm]['status']=='not_run':
                    progress(p,arm);initial=index[p,'raw_perception'];ceiling=protocol['raw_budget_ceiling'][p]
                    if initial['status']!='success':commit(p,arm,dict(status='failed',error='RAW_INITIAL_NOT_RENDERABLE',first_generation_success=False,logical_ceiling=ceiling));continue
                    latest=read(N/'raw_perception'/p/'initial/ATTEMPT.json');body,bindings=baseline(MODEL,e,raw[p],True);c=NamedClient(client,arm);attempts=[]
                    for i in range(2,ceiling+1):
                        req,imgs=feedback(body,bindings,latest['text'],Path(latest['folder'])/'render/GeneratedScreen.png','TSX JSON object')
                        dest=N/arm/p/f'revision-{i:02d}'
                        try:
                            r=code_attempt(c,p,f'revision-{i:02d}',req,imgs,dest,e,emitter);attempts.append(dict(folder=str(dest),status=r['status']))
                            if available(r):latest=r
                        except TerminalBatch as exc:attempts.append(dict(folder=str(dest),status='output_length_ceiling',error=str(exc)));break
                    commit(p,arm,outcome(latest['folder'],latest,True,logical_ceiling=ceiling,attempts=attempts,selection='latest renderable output; scores not read'))
            save(N/'PROGRESS.json',dict(status='generation_complete_pending_metrics',pid=None,closed_rows=100,updated=now()))
        except Exception as exc:
            save(N/'RUN_STOP.json',dict(error=type(exc).__name__+':'+str(exc),traceback=traceback.format_exc(),updated=now()))
            save(N/'PROGRESS.json',dict(status='stopped',pid=None,closed_rows=sum(r['status']!='not_run' for r in rows),updated=now()));raise
        finally:client.close()

if __name__=='__main__':run()
