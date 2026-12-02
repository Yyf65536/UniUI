"""One fixed20 fresh GUIGroup/DSL validation, gated on audited offline stability.

Four paired checkpoints share each new initial DSL. No expansion or score retry.
"""
import os,sys,fcntl,subprocess,time,traceback,math,statistics
from pathlib import Path
from .common import ROOT,N,OLD,GUI,MODEL,read,save,sha,now
from .window import Client,require_dispatch,END,WindowClosed
from viewport_v3_live.client import StopRun,TerminalBatch
from viewport_v3.errors import ContractError
from .engine import generate_dsl,measure,available,NamedClient
from .render import Emitter
from .pipeline import adapt
from .replay import replay as revised_feedback
from mobile_feedback_e2e_v10_runtime1.replay import replay as v10_feedback
from mobile_feedback_v16.transactions import replay as patch_transactions
from mobile_feedback_v2_format.feedback import revise
from viewport_v8.feedback_v6 import replay as deterministic_feedback

PY=ROOT/'.local/perceptual-metrics-venv/bin/python'
DEV=ROOT/'outputs/mobile-feedback20-development-v16-20261116'
ARMS=['no_visual_feedback','previous_feedback','feedback_v10','full']

def prepare():
    assert not (N/'SOURCE_PROTOCOL.json').exists(),'ALREADY_PREPARED_DO_NOT_DUPLICATE'
    require_dispatch();assert read(DEV/'INDEPENDENT_AUDIT.json')['passed']
    assert read(DEV/'TRANSACTION_AUDIT.json')['passed']
    assert read(DEV/'STABILITY_RESULT.json')['passed'],'OFFLINE_STABILITY_REQUIRED'
    assert read(DEV/'STABILITY_RESULT.json')['spec_sha256']==sha(DEV/'STABILITY_GATE.json')
    assert not list(N.glob('grouping/*/client/requests.jsonl'))
    N.mkdir(parents=True,exist_ok=True)
    cohort=read(OLD/'COHORT.json');assert cohort['pages']==list(map(str,range(1,21)))
    save(N/'COHORT.json',cohort)
    source=read(OLD/'SOURCES.json');files=[]
    # Input crop policy and deterministic source detections are fixed and cached.
    # Every model-dependent grouping and DSL output below is freshly requested.
    for p,e in source.items():
        ocr=Path(e['review']['ocr_path']);uied=ocr.parent.parent/'uied'/ocr.name
        for kind,path in [('ocr',ocr),('uied',uied)]:
            dest=N/'detection'/kind/(p+'.json');dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(path.read_bytes());files.extend([path,dest])
        for k in ['source','native_content','reference']:
            path=e['receipt'][k];assert sha(path)==e['receipt'][k+'_sha256'];files.append(Path(path))
    official=N/'SOURCE_OFFICIAL.json';save(official,dict(endpoint='https://api.deepseek.com/chat/completions',wire_model='deepseek-flash',expected_response_model='deepseek-flash'))
    native=N/'OFFICIAL_PROTOCOL.json';save(native,dict(endpoint='https://api.deepseek.com/responses',wire_model='deepseek-flash',expected_response_model='deepseek-flash'))
    files += [ROOT/'research/mobile_feedback_v16_saved_decision_audit.py',ROOT/'research/mobile_feedback_v16_transactions_audit.py',ROOT/'research/mobile_feedback_v16_report.py',official,native,N/'COHORT.json',DEV/'PROTOCOL.json',DEV/'INDEPENDENT_AUDIT.json',DEV/'TRANSACTION_AUDIT.json',DEV/'STABILITY_RESULT.json',DEV/'STABILITY_GATE.json']
    # Bind all inherited method/runtime files, then this new code and dependencies.
    bindings=dict(read(DEV/'PROTOCOL.json')['input_bindings'])
    historical=ROOT/'outputs/mobile-feedback20-e2e-v10-runtime1-20261116/CLOSURE.json'
    history=read(historical)['artifact_bindings']
    assert all(sha(f)==h for f,h in history.items()),'HISTORICAL_RESULT_DRIFT'
    bindings.update(history);files += [historical,DEV/'HISTORICAL_RESULTS_CHECK.json']
    for package in ['mobile_feedback_e2e_v16','mobile_feedback_e2e_v10_runtime1','mobile_feedback_v16','mobile_feedback_v10','mobile_responses_v5','html484_deepseek_official_v3','html484_deepseek_v1','html50_deepseek_v1','html_generation_v5']:
        files+=list((ROOT/'research'/package).glob('*.py'))
    files += list((ROOT/'research/mobile_feedback_e2e_v10').glob('*.py'))+[ROOT/'outputs/mobile-feedback20-e2e-v10-20261116/SOURCE_PROTOCOL.json']
    files += list(GUI.glob('*.py'))+list((GUI/'util').rglob('*.py'))+[ROOT/'research/mobile_source_adapter_v21.py']
    bindings.update({str(p):sha(p) for p in files})
    from html_generation_v5.length_policy_v2 import LADDERS
    protocol=dict(run_root=str(N),models=[MODEL],pages=cohort['pages'],arms=ARMS,workers=3,input_bindings=bindings,
        length_ladders=LADDERS,official_protocol=str(official),logical_cap=100,physical_cap=120,
        downstream_total_physical_cap=300,downstream_total_logical_cap=220,deadline=END.isoformat(),sdk_retries=0,
        prior_validation=str(ROOT/'outputs/mobile-feedback20-e2e-v10-runtime1-20261116'),scope='Fresh model-dependent GUIGroup and shallow/local DSL on the same fixed20 development images. Cached deterministic OCR/UIED and fixed crops reused, so not full uncached timing.',
        outline='functional grouping -> shallow/local hierarchical DSL -> strict composition/compiler -> RN-Web render -> existing feedback module',
        feedback='Same six-stage deterministic repair and one model patch. Preserve legacy and v10 checkpoints; full applies guarded deterministic prefix and disjoint transactions of the same model patch under original runtime plus symmetric OCR checks; then injective binding, pixel-identity jitter guard and source-visible-text recovery and source-supported cross-axis margins / underlined-input container tracks within feedback.',
        paired_arms='Four checkpoints on shared fresh initial DSL: source-adapted no feedback / legacy feedback / unchanged v10 refinement / revised full. Same corrected compiler. No additional model calls for v10 or full refinement.',
        constraints='Original DSL/schema/type/geometry gates unchanged. No content deletion, typography changes, output rerolls or score selection. No new datasets/models.',
        no_automatic_expansion=True,source_subcap=120,created=now())
    save(N/'SOURCE_PROTOCOL.json',protocol)
    save(N/'MATRIX.json',[dict(model=MODEL,page=p,arm=a,status='not_run',metrics=None,render_folder=None,first_generation_success=None) for p in cohort['pages'] for a in ARMS])
    save(N/'ACTIVE_HANDOFF.json',dict(status='prepared_not_launched',pid=None,scope=20,deadline=END.isoformat(),no_automatic_expansion=True,updated=now()))

def prepare_downstream():
    from mobile_source_adapter_v21 import prepare as source_prepare
    from viewport_v8.source_advance_evidence_v3 import inputs,assemble,validated_chunk
    from viewport_v4.common import NODE
    sources={};status={};gold={};tasks=[]
    for receipt in read(N/'COHORT.json')['receipts']:
        p=receipt['page'];folder=N/'grouping'/p;r=read(folder/'RESULT.json')
        sources[p]=dict(receipt=receipt,source_failed=True)
        if r['status']!='success':status[p]=dict(status='failed',failure_phase='source_grouping',upstream=r);continue
        try:
            entry,proof=source_prepare(receipt,N/'detection/ocr'/f'{p}.json',folder/'final/1.json',folder/'group/1.json',folder/'group/1_function.json')
            save(folder/'SOURCE_ADAPTER_PROOF.json',proof);sources[p]=entry;status[p]=dict(status='success',groups=len(entry['preflight']['groups']))
            gold[p]=dict(labels=[],controls=[],basis='not manually annotated; not a reported acceptance gate')
            for task in inputs(entry):task['id']=p+'/'+task['id'];tasks.append(task)
        except (ValueError,AssertionError,KeyError) as exc:
            status[p]=dict(status='failed',failure_phase='source_topology_or_coverage',error=type(exc).__name__+':'+str(exc),upstream=r)
    save(N/'SOURCES.json',sources);save(N/'SOURCE_STATUS.json',status);save(N/'SOURCE_GOLD.json',gold)
    save(N/'SOURCE_TEXT_TASKS.json',tasks)
    subprocess.run([NODE,str(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'),str(N/'SOURCE_TEXT_TASKS.json'),str(N/'SOURCE_TEXT_MEASUREMENTS.json')],env=dict(os.environ,NODE_PATH=str(ROOT/'renderers/node_modules')),check=True)
    measured=read(N/'SOURCE_TEXT_MEASUREMENTS.json');assert measured['network_attempts']==0
    bypage={p:[] for p in sources}
    for row in measured['rows']:
        p,row['id']=row['id'].split('/',1);bypage[p].append(row)
    evidence={p:assemble(e,bypage[p],measured['browser_version']) for p,e in sources.items() if status[p]['status']=='success'}
    for p,e in sources.items():
        if status[p]['status']=='success':validated_chunk(e,e['preflight']['groups'],evidence[p])
    save(N/'SOURCE_ADVANCES.json',evidence)
    parent=read(N/'SOURCE_PROTOCOL.json');bindings=dict(parent['input_bindings'])
    for f in [N/'SOURCE_PROTOCOL.json',*N.glob('SOURCE*.json'),*N.glob('grouping/*/final/*.json'),*N.glob('grouping/*/SOURCE_ADAPTER_PROOF.json')]:bindings[str(f)]=sha(f)
    protocol=dict(parent,input_bindings=bindings,official_protocol=str(N/'OFFICIAL_PROTOCOL.json'),logical_cap=220,physical_cap=300,source_requests_accounted=True)
    save(N/'PROTOCOL.json',protocol)
    for i in range(3):
        w=N/'workers'/str(i);w.mkdir(parents=True,exist_ok=True)
        subprocess.run(['cp','-cR',str(OLD/'workers'/str(i)/'expo'),str(w/'expo')],check=True)

def worker(i):
    protocol=read(N/'PROTOCOL.json');assert all(sha(p)==h for p,h in protocol['input_bindings'].items())
    sources,status,gold,evidence=[read(N/(name+'.json')) for name in ['SOURCES','SOURCE_STATUS','SOURCE_GOLD','SOURCE_ADVANCES']]
    w=N/'workers'/str(i);client=Client(w/'client',MODEL,N/'PROTOCOL.json')
    try:
        with (w/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            for p in protocol['pages'][i::3]:
                if (N/'DISPATCH_STOP.json').exists():raise StopRun('PEER_STOP_DRAIN_ONLY')
                cell=N/'pages'/p;cell.mkdir(parents=True,exist_ok=True)
                if (cell/'ROWS.json').exists():continue
                rows={a:dict(model=MODEL,page=p,arm=a,status='not_run',metrics=None,render_folder=None,first_generation_success=None) for a in ARMS}
                def commit(a,folder,first,gen):
                    rows[a].update(status='success',render_folder=str(folder),first_generation_success=first,structural_corrections=gen['structural_corrections'],geometry_pass=read(folder/'STRONG_GATE.json')['geometry_check_passed'])
                    save(cell/'PARTIAL.json',rows)
                save(w/'PROGRESS.json',dict(page=p,stage='generation',updated=now()))
                if status[p]['status']!='success':
                    for a in ARMS:rows[a].update(status='failed',error=status[p],first_generation_success=False)
                else:
                    e=sources[p];emitter=Emitter(gold[p],w/'expo',port=8801+i);c=NamedClient(client,'structured')
                    try:
                        gen=generate_dsl(c,MODEL,p,e,evidence[p],e,cell/'initial',True)
                        result=measure(cell/'initial',e,emitter,True);first=gen['all_stages_first'] and available(result)
                        if not available(result):raise TerminalBatch('INITIAL_RENDER_FAILED')
                        initial=cell/'initial';sh,lo=read(initial/'shallow.json'),read(initial/'local.json');s,l,proof=adapt(sh,lo,e)
                        save(cell/'SOURCE_ADAPTATION.json',proof);nv=initial
                        if (s,l)!=(sh,lo):nv=emitter(cell/'adapted',s,l,e)
                        commit('no_visual_feedback',nv,first,gen)
                        f,_=deterministic_feedback(nv,cell/'deterministic',e,emit=emitter)
                        patch=revise(c,MODEL,p,e,f,cell/'position-patch',emitter);previous=Path(patch['folder'])
                        commit('previous_feedback',previous,first,gen)
                        v10=v10_feedback(previous,cell/'v10-feedback',e,emitter)
                        commit('feedback_v10',v10,first,gen)
                        guarded=patch_transactions(nv,f,cell/'position-patch',cell/'legacy-transactions',e,emitter)
                        final=revised_feedback(guarded,cell/'revised-feedback',e,emitter)
                        commit('full',final,first,gen)
                    except (ContractError,TerminalBatch) as exc:
                        for a in ARMS:
                            if rows[a]['status']=='not_run':rows[a].update(status='failed',error=type(exc).__name__+':'+str(exc),first_generation_success=False)
                        save(cell/'TERMINAL.json',dict(error=str(exc),traceback=traceback.format_exc()))
                save(cell/'ROWS.json',list(rows.values()))
    except BaseException as exc:
        save(N/'DISPATCH_STOP.json',dict(error=type(exc).__name__+':'+str(exc),worker=i,updated=now()));raise
    finally:client.close()

def coordinate(phase):
    processes=[]
    for i in range(3):
        log=(N/(phase+'-'+str(i)+'.log')).open('x')
        processes.append(subprocess.Popen([str(GUI/'.venv/bin/python' if phase=='source' else PY),'-u','-m','mobile_feedback_e2e_v16.run',phase,str(i)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT));log.close()
    save(N/'ACTIVE_HANDOFF.json',dict(status=phase,pid=os.getpid(),worker_pids=[p.pid for p in processes],deadline=END.isoformat(),scope=20,no_automatic_expansion=True,updated=now()))
    while any(p.poll() is None for p in processes):
        if any(p.poll() not in (None,0) for p in processes):save(N/'DISPATCH_STOP.json',dict(error='WORKER_STOP_PRESERVED',phase=phase,updated=now()))
        save(N/'PROGRESS.json',dict(status=phase,closed_sources=len(list(N.glob('grouping/*/RESULT.json'))),closed_pages=len(list(N.glob('pages/*/ROWS.json'))),updated=now()));time.sleep(5)
    assert all(p.returncode==0 for p in processes),'WORKER_STOP_PRESERVED'

def finish():
    rows=[r for p in read(N/'COHORT.json')['pages'] for r in read(N/'pages'/p/'ROWS.json')];assert len(rows)==20*len(ARMS)
    save(N/'MATRIX.json',rows);save(N/'METRIC_MANIFEST.json',dict(rows=rows,sources=str(N/'SOURCES.json')))
    from paper_pipeline_v1_1.metrics import run as metrics
    metrics(N/'METRIC_MANIFEST.json',N/'metrics')
    save(N/'PROGRESS.json',dict(status='complete_pending_audit',closed_pages=20,closed_rows=20*len(ARMS),updated=now()))

def run():
    N.mkdir(parents=True,exist_ok=True)
    with (N/'coordinator.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prepare();coordinate('source');prepare_downstream();coordinate('worker');finish()

if __name__=='__main__':
    if len(sys.argv)>1:
        if sys.argv[1]=='source':
            try:
                from .group import run as grouping
                grouping(int(sys.argv[2]))
            except BaseException as exc:
                save(N/'DISPATCH_STOP.json',dict(error=type(exc).__name__+':'+str(exc),phase='source',updated=now()));raise
        else:worker(int(sys.argv[2]))
    else:run()
