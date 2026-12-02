"""Authorized frozen-v17 expansion:85 total,20 reused and65 newly generated."""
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
from mobile_feedback_v17.transactions import replay as patch_transactions
from mobile_feedback_v2_format.feedback import revise
from viewport_v8.feedback_v6 import replay as deterministic_feedback

PY=ROOT/'.local/perceptual-metrics-venv/bin/python'
DEV=ROOT/'outputs/mobile-feedback20-development-v17-20261116'
PRIOR=ROOT/'outputs/mobile-feedback20-e2e-v16-20261116'
DATA=ROOT/'outputs/mobile-en85-feedback-v2-20261115'
PAGES=list(map(str,range(1,86)))
NEW=list(map(str,range(21,86)))
ARMS=['no_visual_feedback','previous_feedback','feedback_v10','full']

def prepare():
    assert not (N/'SOURCE_PROTOCOL.json').exists(),'ALREADY_PREPARED_DO_NOT_DUPLICATE'
    require_dispatch()
    for name in ['INDEPENDENT_AUDIT.json','TRANSACTION_AUDIT.json','FINAL_INTEGRITY_AUDIT.json','STABILITY_RESULT.json']:
        assert read(DEV/name)['passed']
    assert read(DEV/'STABILITY_RESULT.json')['spec_sha256']==sha(DEV/'STABILITY_GATE.json')
    bindings=dict(read(DEV/'PROTOCOL.json')['input_bindings'])
    for previous in [PRIOR,DEV]:
        history=read(previous/'CLOSURE.json')['artifact_bindings']
        assert all(sha(f)==h for f,h in history.items()),'HISTORICAL_RESULT_DRIFT'
        bindings.update(history);bindings[str(previous/'CLOSURE.json')]=sha(previous/'CLOSURE.json')
    cohort=read(DATA/'COHORT.json');original=read(PRIOR/'COHORT.json')
    assert cohort['pages']==PAGES and original['pages']==PAGES[:20]
    checks=[]
    for a,b in zip(cohort['receipts'][:20],original['receipts']):
        assert all(a[k]==b[k] for k in ['page','source_sha256','native_content_sha256','reference_sha256','crop_xyxy','canvas','transform'])
        checks.append(dict(page=a['page'],source_native_reference_hashes_equal=True,path_aliases_only=True))
    cohort['receipts']=original['receipts']+cohort['receipts'][20:]
    cohort.update(selection='All85 archived fixed filenames; no quality selection. Development20 reused; extension65 new model-dependent generation under frozen v17. All85 previously exposed to older source-adapter development.',strata={'development20':PAGES[:20],'extension65':NEW})
    save(N/'COHORT.json',cohort);save(N/'INPUT_ALIAS_AUDIT.json',checks)
    files=[DATA/'COHORT.json',N/'COHORT.json',N/'INPUT_ALIAS_AUDIT.json',Path(cohort['archive_mapping'])]
    for receipt in cohort['receipts']:
        p=receipt['page']
        for k in ['source','native_content','reference']:
            assert sha(receipt[k])==receipt[k+'_sha256'];files.append(Path(receipt[k]))
        assert receipt['canvas']==[375,642] and receipt['crop_xyxy']==[0,96,1440,2560]
        for kind in ['ocr','uied']:
            source=(PRIOR if int(p)<=20 else DATA)/'detection'/kind/(p+'.json')
            dest=N/'detection'/kind/(p+'.json');dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(source.read_bytes());files.extend([source,dest])
    official=N/'SOURCE_OFFICIAL.json';save(official,dict(endpoint='https://api.deepseek.com/chat/completions',wire_model='deepseek-flash',expected_response_model='deepseek-flash'))
    native=N/'OFFICIAL_PROTOCOL.json';save(native,dict(endpoint='https://api.deepseek.com/responses',wire_model='deepseek-flash',expected_response_model='deepseek-flash'))
    files += [official,native]
    for package in ['mobile85_feedback_v17','mobile_feedback_v17']:
        files+=list((ROOT/'research'/package).glob('*.py'))
    bindings.update({str(f):sha(f) for f in files})
    from html_generation_v5.length_policy_v2 import LADDERS
    protocol=dict(run_root=str(N),models=[MODEL],pages=NEW,cohort_pages=PAGES,arms=ARMS,workers=3,input_bindings=bindings,
        length_ladders=LADDERS,official_protocol=str(official),logical_cap=325,physical_cap=390,
        downstream_total_physical_cap=975,downstream_total_logical_cap=715,deadline=END.isoformat(),sdk_retries=0,
        authorization='User approved expansion after seeing fixed20 results on2026-11-17. Exactly85 total, reuse20 and newly generate65;228 not authorized in this run.',
        scope='Frozen feedback v17; four checkpoints share initial DSL. First20 reuse audited saved outputs and scores;65 get fresh GUIGroup/shallow-local DSL. All85 previously exposed to source-adapter development, not heldout.',
        outline='functional grouping -> shallow/local hierarchical DSL -> strict composition/compiler -> RN-Web render -> feedback',
        method_version='mobile_feedback_v17',frozen_method_reference=str(DEV/'CLOSURE.json'),
        paired_arms='no_visual_feedback / previous_feedback / feedback_v10 / full_v17. Same corrected compiler. No extra model calls for v10 or full refinement.',
        constraints='Original schema/type/geometry gates, content/leaf styles/actions/order and numeric limits unchanged; no quality retries or version selection. Only deterministic source OCR/UIED cached.',
        reporting='Complete340 rows; success/failure/not_run distinct; scores null on failures. Report85, development20, extension65 separately, paired common n and per-metric n, all14 metrics. No automatic expansion beyond85.',
        no_automatic_expansion=True,source_subcap=390,created=now())
    save(N/'SOURCE_PROTOCOL.json',protocol)
    save(N/'METHOD_FREEZE.json',dict(method='mobile_feedback_v17',implementation={str(f):sha(f) for f in (ROOT/'research/mobile_feedback_v17').glob('*.py')},runner={str(f):sha(f) for f in Path(__file__).parent.glob('*.py')},scope85=True,no_more_tuning_on_extension65=True,created=now()))
    old={(r['page'],r['arm']):r for r in read(PRIOR/'metrics/RESULTS.json')['rows']};new={r['page']:r for r in read(DEV/'metrics/RESULTS.json')['rows']};reused=[]
    for p in PAGES[:20]:
        rows=[]
        for arm in ARMS:
            row=dict(old[p,arm]);row['result_origin']='reused_development20'
            if arm=='full':
                row.update(render_folder=new[p]['render_folder'],metrics=new[p]['metrics'],image_sha256=new[p]['image_sha256'],ocr_bindings=new[p].get('ocr_bindings'),text_diagnostics=new[p].get('text_diagnostics'))
                row['geometry_pass']=read(Path(row['render_folder'])/'STRONG_GATE.json')['geometry_check_passed']
            rows.append(row)
        save(N/'pages'/p/'ROWS.json',rows);reused+=rows
    save(N/'REUSED_ROWS.json',reused)
    save(N/'MATRIX.json',reused+[dict(model=MODEL,page=p,arm=a,status='not_run',metrics=None,render_folder=None,first_generation_success=None,result_origin='fresh_extension65') for p in NEW for a in ARMS])
    save(N/'ACTIVE_HANDOFF.json',dict(status='prepared_not_launched',pid=None,scope=85,new_pages=65,deadline=END.isoformat(),no_automatic_expansion=True,updated=now()))

def prepare_downstream():
    from mobile_source_adapter_v21 import prepare as source_prepare
    from viewport_v8.source_advance_evidence_v3 import inputs,assemble,validated_chunk
    from viewport_v4.common import NODE
    sources=read(PRIOR/'SOURCES.json');status=read(PRIOR/'SOURCE_STATUS.json');gold=read(PRIOR/'SOURCE_GOLD.json');tasks=[]
    for receipt in [r for r in read(N/'COHORT.json')['receipts'] if r['page'] in NEW]:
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
    evidence={p:assemble(e,bypage[p],measured['browser_version']) for p,e in sources.items() if p in NEW and status[p]['status']=='success'}
    evidence.update(read(PRIOR/'SOURCE_ADVANCES.json'))
    for p,e in sources.items():
        if status[p]['status']=='success':validated_chunk(e,e['preflight']['groups'],evidence[p])
    save(N/'SOURCE_ADVANCES.json',evidence)
    parent=read(N/'SOURCE_PROTOCOL.json');bindings=dict(parent['input_bindings'])
    for f in [N/'METHOD_FREEZE.json',N/'SOURCE_PROTOCOL.json',*N.glob('SOURCE*.json'),*N.glob('grouping/*/final/*.json'),*N.glob('grouping/*/SOURCE_ADAPTER_PROOF.json')]:bindings[str(f)]=sha(f)
    protocol=dict(parent,input_bindings=bindings,official_protocol=str(N/'OFFICIAL_PROTOCOL.json'),logical_cap=715,physical_cap=975,source_requests_accounted=True)
    save(N/'PROTOCOL.json',protocol)
    for i in range(3):
        w=N/'workers'/str(i);w.mkdir(parents=True,exist_ok=True)
        subprocess.run(['cp','-cR',str(PRIOR/'workers'/str(i)/'expo'),str(w/'expo')],check=True)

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
                    e=sources[p];emitter=Emitter(gold[p],w/'expo',port=8821+i);c=NamedClient(client,'structured')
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
        processes.append(subprocess.Popen([str(GUI/'.venv/bin/python' if phase=='source' else PY),'-u','-m','mobile85_feedback_v17.run',phase,str(i)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT));log.close()
    save(N/'ACTIVE_HANDOFF.json',dict(status=phase,pid=os.getpid(),worker_pids=[p.pid for p in processes],deadline=END.isoformat(),scope=85,no_automatic_expansion=True,updated=now()))
    while any(p.poll() is None for p in processes):
        if any(p.poll() not in (None,0) for p in processes):save(N/'DISPATCH_STOP.json',dict(error='WORKER_STOP_PRESERVED',phase=phase,updated=now()))
        save(N/'PROGRESS.json',dict(status=phase,closed_sources=len(list(N.glob('grouping/*/RESULT.json'))),closed_pages=len(list(N.glob('pages/*/ROWS.json'))),updated=now()));time.sleep(5)
    assert all(p.returncode==0 for p in processes),'WORKER_STOP_PRESERVED'

def finish(paused=False):
    index={(r['page'],r['arm']):r for r in read(N/'MATRIX.json')}
    for p in NEW:
        cell=N/'pages'/p
        if (cell/'ROWS.json').exists():rs=read(cell/'ROWS.json')
        elif (cell/'PARTIAL.json').exists():rs=list(read(cell/'PARTIAL.json').values())
        else:rs=[]
        for row in rs:row['result_origin']='fresh_extension65';index[p,row['arm']]=row
        source=N/'grouping'/p/'RESULT.json'
        if source.exists() and read(source)['status']=='failed':
            for arm in ARMS:
                if index[p,arm]['status']=='not_run':index[p,arm].update(status='failed',failure_phase='source_grouping',error=read(source),first_generation_success=False)
    rows=[index[p,a] for p in PAGES for a in ARMS];assert len(rows)==340
    save(N/'MATRIX.json',rows)
    fresh=[r for r in rows if r['page'] in NEW]
    if (N/'SOURCES.json').exists() and any(r['status']=='success' for r in fresh):
        save(N/'METRIC_MANIFEST_NEW65.json',dict(rows=fresh,sources=str(N/'SOURCES.json')))
        from paper_pipeline_v1_1.metrics import run as metrics
        measured=metrics(N/'METRIC_MANIFEST_NEW65.json',N/'metrics-new65')['rows']
        index.update({(r['page'],r['arm']):r for r in measured})
    rows=[index[p,a] for p in PAGES for a in ARMS]
    save(N/'metrics/RESULTS.json',dict(rows=rows,scope='85 total;20 reused exact original metric rows,65 newly scored',new_model_pages=65,created=now()))
    binds={str(N/'REUSED_ROWS.json'):sha(N/'REUSED_ROWS.json')}
    if (N/'metrics-new65/RESULTS.json').exists():binds[str(N/'metrics-new65/RESULTS.json')]=sha(N/'metrics-new65/RESULTS.json')
    save(N/'metrics/PROTOCOL.json',dict(inputs=binds,metrics_count=14,old_scores_reused_exactly=True))
    save(N/'PROGRESS.json',dict(status='paused_pending_audit' if paused else 'complete_pending_audit',closed_pages=sum(all(index[p,a]['status']!='not_run' for a in ARMS) for p in PAGES),closed_rows=sum(r['status']!='not_run' for r in rows),total_pages=85,total_rows=340,updated=now()))

def run(prepared=False):
    N.mkdir(parents=True,exist_ok=True)
    with (N/'coordinator.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if prepared:
            manifest=read(N/'SOURCE_PROTOCOL.json')
            assert manifest['pages']==NEW and manifest['cohort_pages']==PAGES
            assert all(sha(f)==h for f,h in manifest['input_bindings'].items())
            assert not (N/'ALL_REQUESTS.jsonl').exists(),'DO_NOT_RESTART_PAID_RUN'
        else:prepare()
        try:
            coordinate('source');prepare_downstream();coordinate('worker')
        except BaseException as exc:
            save(N/'RUN_STOP.json',dict(error=type(exc).__name__+':'+str(exc),traceback=traceback.format_exc(),updated=now()))
            finish(paused=True)
            raise
        finish()

if __name__=='__main__':
    if len(sys.argv)>1:
        if sys.argv[1]=='prepare':
            N.mkdir(parents=True,exist_ok=True)
            with (N/'coordinator.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);prepare()
        elif sys.argv[1]=='execute':run(prepared=True)
        elif sys.argv[1]=='source':
            try:
                from .group import run as grouping
                grouping(int(sys.argv[2]))
            except BaseException as exc:
                save(N/'DISPATCH_STOP.json',dict(error=type(exc).__name__+':'+str(exc),phase='source',updated=now()));raise
        else:worker(int(sys.argv[2]))
    else:run()
