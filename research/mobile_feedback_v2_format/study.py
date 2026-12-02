"""Prospective same-model five-arm validation; disjoint worker processes."""
import os,sys,json,math,fcntl,subprocess,time,traceback
from pathlib import Path
from mobile_en20_v2.common import ROOT,N as OLD,MODEL,read,save,sha,now
from mobile_en20_v2.data import ARMS
from mobile_paper20_v1.prompts import baseline,feedback
from mobile_paper20_v1.engine import NamedClient
from viewport_v3_live.client import TerminalBatch
from viewport_v3.errors import ContractError
from viewport_v8.feedback_v6 import replay
from .engine import generate_dsl,measure,available,code_attempt
from .render import Emitter
from .pipeline import adapt
from .feedback import revise
from .window import Client,WindowClosed,require_dispatch,END

N=ROOT/'outputs/mobile-en20-feedback-v2-format-20261115'
PY=ROOT/'.local/perceptual-metrics-venv/bin/python'

def prepare(root=N,source=OLD):
    root,source=Path(root),Path(source);root.mkdir(parents=True,exist_ok=True)
    if (root/'PROTOCOL.json').exists():return
    offline=read(ROOT/'outputs/mobile-feedback-v2-offline-20261115/AUDIT.json')
    assert offline['valid_dsl_typechecked']==18 and offline['schema_not_relaxed']
    for name in ('COHORT','SOURCES','SOURCE_STATUS','RAW_PERCEPTION','SOURCE_GOLD','SOURCE_ADVANCES','OFFICIAL_PROTOCOL'):
        save(root/(name+'.json'),read(source/(name+'.json')))
    old=read(source/'PROTOCOL.json');bindings=dict(old['input_bindings'])
    for f in [ROOT/'research/mobile_feedback_audit_v1.py',ROOT/'research/mobile_feedback_v2/window.py']:
        bindings[str(f)]=sha(f)
    for folder in ('mobile_feedback_v2_format','mobile_responses_v5'):
        for f in (ROOT/'research'/folder).glob('*.py'):bindings[str(f)]=sha(f)
    assert read(ROOT/'outputs/mobile-native-schema-probe-v3-20261115/SUMMARY.json')['both_first_valid']
    assert read(ROOT/'outputs/mobile-native-compiler-offline-20261115/AUDIT.json')['all_passed']
    for f in [ROOT/'outputs/mobile-native-compiler-offline-20261115/AUDIT.json',ROOT/'outputs/mobile-native-all-schema-offline-20261115/AUDIT.json',ROOT/'outputs/mobile-native-schema-probe-v3-20261115/SUMMARY.json']:
        bindings[str(f)]=sha(f)
    assert read(ROOT/'outputs/mobile-native-all-schema-offline-20261115/AUDIT.json')['exact_roundtrips']==75
    for f in [ROOT/'outputs/mobile-native-routing-offline-20261115/AUDIT.json',ROOT/'outputs/mobile-schema-format-offline-20261115/AUDIT.json']:
        assert read(f)['new_api_calls']==0
        bindings[str(f)]=sha(f)
    official=root/'OFFICIAL_PROTOCOL.json';save(official,dict(endpoint='https://api.deepseek.com/responses',wire_model='deepseek-flash',expected_response_model='deepseek-flash'))
    for f in root.glob('*.json'):bindings[str(f)]=sha(f)
    for f in [source/'PROTOCOL.json',source/'SUMMARY.json',source/'metrics/RESULTS.json',ROOT/'outputs/mobile-feedback-v2-offline-20261115/AUDIT.json']:bindings[str(f)]=sha(f)
    p=dict(old,run_root=str(root),official_protocol=str(root/'OFFICIAL_PROTOCOL.json'),input_bindings=bindings,
        created=now(),method_version='mobile-feedback-v2-format-candidate',native_schema_transport='All arms use official Responses JSON Schema with instance-format instructions. Only unreachable schema definitions pruned; accepted instance language unchanged. Declared optional-null decodes as absence; unknown fields and other violations retained for strict canonical validator and its one-correction limit.',historical_protocol=str(source/'PROTOCOL.json'),
        logical_cap=400,physical_cap=600,source_requests_reused=42,workers=3,
        deadline=END.isoformat(),deadline_reserve='every physical attempt reserves its entire frozen stream deadline plus240seconds; no dispatch after08:46 for32K',
        feedback_schedule='source adaptation, fixed six-stage deterministic layout replay, then at most one source-bound container-spacing patch; no entire-tree rewrite',
        feedback_invariants='all payloads, IDs, hierarchy, order, leaf styles and actions fixed; targeted numeric spacing only; strict recompile/rerender, no new geometry issue, no >1px unrelated text movement or source-bound text position regression; >=1px aggregate diagnosed improvement; image scores never read',
        arms_definition=dict(old['arms_definition'],full='shared initial DSL -> source adaptation -> deterministic six-stage layout feedback -> one source-bound container patch if eligible; all artifacts preserved'),
        prospective_expansion_gate=dict(min_final_success=19,min_first_success=16,denominator=20,
            full_minus_no_feedback_paired=dict(ssim_min_delta=-0.005,lpips_max_delta=0.005,text_iou_min_delta=-0.01,center_distance_max_delta=0.001),
            require_positive_paired_ssim_against=['image_only','raw_perception'],min_comparison_pairs=10,
            all_history_and_ledger_verified=True,no_quality_rerolls=True,
            note='Operational expansion decision, not hypothesis test or individual output selection; all14metrics reported including losses'))
    save(root/'PROTOCOL.json',p);save(root/'PROTOCOL_BINDING.json',dict(sha256=sha(root/'PROTOCOL.json')))
    save(root/'MATRIX.json',[dict(model=MODEL,page=p,arm=a,status='not_run',metrics=None,render_folder=None,first_generation_success=None) for p in old['pages'] for a in ARMS])
    for i in range(3):
        w=root/'workers'/str(i);w.mkdir(parents=True,exist_ok=True)
        if not (w/'expo').exists():subprocess.run(['cp','-cR',str(source/'expo'),str(w/'expo')],check=True)
    save(root/'ACTIVE_HANDOFF.json',dict(status='prepared_not_launched',protocol=str(root/'PROTOCOL.json'),deadline=END.isoformat(),created=now()))

def outcome(folder,result,first,**extra):
    good=available(result)
    return dict(status='success' if good else 'failed',render_folder=str(folder) if good else None,metrics=None,
        first_generation_success=first,typechecked=result.get('typechecked',False),geometry_pass=result.get('geometry_pass'),
        error=None if good else result.get('errors',result['status']),**extra)

def worker(root,index):
    root=Path(root);w=root/'workers'/str(index);protocol=read(root/'PROTOCOL.json')
    assert sha(root/'PROTOCOL.json')==read(root/'PROTOCOL_BINDING.json')['sha256']
    sources,raw,gold,evidence=[read(root/(n+'.json')) for n in ('SOURCES','RAW_PERCEPTION','SOURCE_GOLD','SOURCE_ADVANCES')]
    statuses=read(root/'SOURCE_STATUS.json');client=Client(w/'client',MODEL,root/'PROTOCOL.json')
    with (w/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            for p in protocol['pages'][index::protocol['workers']]:
                closed=root/'pages'/p/'ROWS.json'
                if closed.exists():continue
                require_dispatch();cell=root/'pages'/p;cell.mkdir(parents=True,exist_ok=True);e=sources[p];emitter=Emitter(gold[p],w/'expo',port=8591+index)
                rows={a:dict(model=MODEL,page=p,arm=a,status='not_run',metrics=None,render_folder=None,first_generation_success=None) for a in ARMS}
                partial=cell/'PARTIAL.json'
                if partial.exists():rows=read(partial)
                def commit(a,r):rows[a].update(r);save(partial,rows)
                save(w/'PROGRESS.json',dict(page=p,stage='structured',pid=os.getpid(),updated=now()))
                if rows['full']['status']=='not_run':
                    c=NamedClient(client,'structured');first=False
                    try:
                        if statuses[p]['status']!='success':raise TerminalBatch('SOURCE_PREPARATION_FAILED')
                        gen=generate_dsl(c,MODEL,p,e,evidence[p],e,cell/'initial',True)
                        initial=measure(cell/'initial',e,emitter,True);first=gen['all_stages_first'] and available(initial)
                        if not available(initial):raise TerminalBatch('INITIAL_RENDER_FAILED')
                        nv=cell/'initial';sh,lo=read(nv/'shallow.json'),read(nv/'local.json');s,l,proof=adapt(sh,lo,e)
                        save(cell/'SOURCE_ADAPTATION.json',proof)
                        if (s,l)!=(sh,lo):
                            nv=cell/'adapted'
                            if not nv.exists():emitter(nv,s,l,e)
                        commit('no_visual_feedback',outcome(nv,read(nv/'evaluation/RESULT.json'),first,structural_corrections=gen['structural_corrections']))
                        suffix=cell/'deterministic'
                        if (suffix/'RESULT.json').exists():f=Path(read(suffix/'RESULT.json')['final_folder'])
                        else:f,_=replay(nv,suffix,e,emit=emitter)
                        result=revise(c,MODEL,p,e,f,cell/'position-patch',emitter);f=Path(result['folder'])
                        commit('full',outcome(f,read(f/'evaluation/RESULT.json'),first,structural_corrections=gen['structural_corrections'],feedback=result))
                    except (TerminalBatch,ContractError) as exc:
                        for a in ('full','no_visual_feedback'):
                            if rows[a]['status']=='not_run':commit(a,dict(status='failed',error=str(exc),failure_phase='generation_schema_or_compile',first_generation_success=first))
                        save(cell/'STRUCTURED_TERMINAL.json',dict(error=str(exc),type=type(exc).__name__))
                for arm,with_raw in [('image_only',False),('raw_perception',True)]:
                    if rows[arm]['status']!='not_run':continue
                    save(w/'PROGRESS.json',dict(page=p,stage=arm,pid=os.getpid(),updated=now()))
                    body,bindings=baseline(MODEL,e,raw[p],with_raw);c=NamedClient(client,arm);dest=cell/arm/'initial'
                    try:
                        r=code_attempt(c,p,'initial',body,bindings,dest,e,emitter);commit(arm,outcome(dest,r,available(r)))
                    except TerminalBatch as exc:commit(arm,dict(status='failed',error=str(exc),first_generation_success=False))
                arm='raw_perception_budget'
                if rows[arm]['status']=='not_run':
                    ceiling=protocol['raw_budget_ceiling'][p]
                    if rows['raw_perception']['status']!='success':commit(arm,dict(status='failed',error='RAW_INITIAL_NOT_RENDERABLE',first_generation_success=False))
                    else:
                        latest=read(cell/'raw_perception/initial/ATTEMPT.json');body,bindings=baseline(MODEL,e,raw[p],True);c=NamedClient(client,arm);attempts=[]
                        for i in range(2,ceiling+1):
                            b,imgs=feedback(body,bindings,latest['text'],Path(latest['folder'])/'render/GeneratedScreen.png','TSX JSON object')
                            try:
                                r=code_attempt(c,p,f'revision-{i:02d}',b,imgs,cell/arm/f'revision-{i:02d}',e,emitter);attempts.append(dict(folder=r['folder'],status=r['status']))
                                if available(r):latest=r
                            except TerminalBatch as exc:attempts.append(dict(status='output_length_ceiling',error=str(exc)));break
                        commit(arm,outcome(latest['folder'],latest,True,logical_ceiling=ceiling,attempts=attempts,selection='latest renderable, never scored'))
                save(closed,list(rows.values()));print('closed',p,flush=True)
            save(w/'PROGRESS.json',dict(status='complete',pid=None,updated=now()))
        except WindowClosed as exc:
            save(w/'PROGRESS.json',dict(status='paused_deadline',reason=str(exc),pid=None,updated=now()))
        except BaseException as exc:
            save(w/'STOP.json',dict(error=type(exc).__name__+':'+str(exc),traceback=traceback.format_exc(),updated=now()))
            save(root/'DISPATCH_STOP.json',dict(worker=index,reason='worker exception; in-flight peers drain',updated=now()));raise
        finally:client.close()

def collect(root):
    matrix=read(root/'MATRIX.json');index={(r['page'],r['arm']):r for r in matrix}
    for f in sorted((root/'pages').glob('*/PARTIAL.json')):
        for row in read(f).values():index[row['page'],row['arm']].update(row)
    save(root/'MATRIX.json',matrix);return matrix

def run(root=N):
    root=Path(root);require_dispatch()
    with (root/'coordinator.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        procs=[]
        for i in range(read(root/'PROTOCOL.json')['workers']):
            log=(root/'workers'/str(i)/'worker.log').open('ab',buffering=0)
            proc=subprocess.Popen([str(PY),'-u','-m','mobile_feedback_v2_format.study','worker',str(root),str(i)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            log.close();procs.append(proc)
        save(root/'ACTIVE_HANDOFF.json',dict(status='running',pid=os.getpid(),worker_pids=[p.pid for p in procs],deadline=END.isoformat(),updated=now()))
        while any(p.poll() is None for p in procs):
            rows=collect(root);save(root/'PROGRESS.json',dict(status='running',closed_rows=sum(r['status']!='not_run' for r in rows),total=len(rows),updated=now()))
            time.sleep(5)
        rows=collect(root);status='generation_complete' if all(r['status']!='not_run' for r in rows) else 'paused_deadline' if all(p.returncode==0 for p in procs) else 'stopped'
        save(root/'ACTIVE_HANDOFF.json',dict(status=status,pid=None,worker_exit_codes=[p.returncode for p in procs],deadline=END.isoformat(),updated=now()))
        if status=='generation_complete':
            subprocess.run([str(PY),'-u','-m','mobile_feedback_v2_format.report',str(root)],cwd=ROOT,check=True)

if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare()
    elif sys.argv[1]=='worker':worker(Path(sys.argv[2]),int(sys.argv[3]))
    else:run(Path(sys.argv[2]) if len(sys.argv)>2 else N)
