"""Resume unfinished cells only, retaining the stopped run as immutable evidence."""
import os,sys,time,json,fcntl,subprocess,traceback,shutil
from pathlib import Path
from copy import deepcopy
from mobile228_feedback_v17.common import ROOT,NEW,PAGES,ARMS,STRUCTURED,MODEL,read,save,sha,now
from .window import Client,START,END,require_dispatch,WindowClosed

OLD=ROOT/'outputs/mobile228-feedback-v17-20261117'
N=ROOT/'outputs/mobile228-feedback-v17-continuation-1-20261117'
PY=ROOT/'.local/perceptual-metrics-venv/bin/python'
MODULE='mobile228_feedback_v17_continuation1.run'
TERMINAL={'success','failed'}

def engine():
    import mobile228_feedback_v17.run as frozen
    # Only the run directory, transport, and scheduling window change.
    frozen.N=N;frozen.Client=Client;frozen.START=START;frozen.END=END
    frozen.require_dispatch=require_dispatch;frozen.WindowClosed=WindowClosed
    return frozen

def validate_history():
    closure=read(OLD/'CLOSURE.json')
    assert all(sha(f)==h for f,h in closure['artifact_bindings'].items()),'OLD_CLOSURE_DRIFT'
    protocol=read(N/'PROTOCOL.json')
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items()),'RECOVERY_BINDING_DRIFT'
    original=(OLD/'ALL_REQUESTS.jsonl').read_bytes();current=(N/'ALL_REQUESTS.jsonl').read_bytes()
    assert current.startswith(original),'ORIGINAL_LEDGER_PREFIX_CHANGED'
    for i in range(6):
        assert (N/f'workers/{i}/client/requests.jsonl').read_bytes().startswith((OLD/f'workers/{i}/client/requests.jsonl').read_bytes())
    return len(closure['artifact_bindings'])

def prepare():
    assert not (N/'PROTOCOL.json').exists(),'ALREADY_PREPARED'
    auth=read(N/'AUTHORIZATION_V2.json');assert auth['start']==START.isoformat() and auth['end']==END.isoformat()
    assert auth['retryable_empty_terminal_max_physical_attempts']==3
    closure=read(OLD/'CLOSURE.json');assert all(sha(f)==h for f,h in closure['artifact_bindings'].items())
    original=read(OLD/'metrics/RESULTS.json')['rows'];assert len(original)==1596
    save(N/'ORIGINAL_ROWS.json',original)
    matrix=deepcopy(original)
    target=next(r for r in matrix if (r['page'],r['arm'])==('219','raw_perception'))
    assert target['status']=='incomplete'
    target.clear();target.update(model=MODEL,page='219',arm='raw_perception',status='not_run',metrics=None,render_folder=None,first_generation_success=False,result_origin='authorized_retry_of_preserved_empty_terminal',prior_result=str(OLD/'metrics/RESULTS.json'))
    save(N/'MATRIX.json',matrix);save(N/'BASE_MATRIX.json',matrix)
    for name in ['COHORT.json','OFFICIAL_PROTOCOL.json','SOURCES.json','SOURCE_STATUS.json','SOURCE_GOLD.json','SOURCE_ADVANCES.json','RAW_PERCEPTION.json']:
        shutil.copy2(OLD/name,N/name)
    shutil.copy2(OLD/'ALL_REQUESTS.jsonl',N/'ALL_REQUESTS.jsonl')
    for p in NEW:
        rows={r['arm']:r for r in matrix if r['page']==p};cell=N/'pages'/p
        save(cell/'PARTIAL.json',rows)
        if all(r['status'] in TERMINAL for r in rows.values()):save(cell/'ROWS.json',list(rows.values()))
        old_attempt=OLD/'pages'/p/'raw_perception/initial/ATTEMPT.json'
        if rows['raw_perception']['status']=='success':
            assert old_attempt.exists();dest=cell/'raw_perception/initial/ATTEMPT.json';dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(old_attempt,dest)
    for i in range(6):
        w=N/'workers'/str(i);(w/'client').mkdir(parents=True,exist_ok=True)
        shutil.copy2(OLD/f'workers/{i}/client/requests.jsonl',w/'client/requests.jsonl')
        subprocess.run(['cp','-cR',str(OLD/f'workers/{i}/expo'),str(w/'expo')],check=True)
    protocol=deepcopy(read(OLD/'PROTOCOL.json'));bindings=protocol['input_bindings']
    for name in ['AUTHORIZATION_V2.json','ORIGINAL_ROWS.json','BASE_MATRIX.json','COHORT.json','OFFICIAL_PROTOCOL.json','SOURCES.json','SOURCE_STATUS.json','SOURCE_GOLD.json','SOURCE_ADVANCES.json','RAW_PERCEPTION.json']:
        f=N/name;bindings[str(f)]=sha(f)
    for f in [OLD/'CLOSURE.json',OLD/'metrics/RESULTS.json',OLD/'ALL_REQUESTS.jsonl',*Path(__file__).parent.glob('*.py')]:bindings[str(f)]=sha(f)
    protocol.update(run_root=str(N),input_bindings=bindings,official_protocol=str(N/'OFFICIAL_PROTOCOL.json'),start=START.isoformat(),deadline=END.isoformat(),physical_cap=4300,prior_physical_requests=1115,dispatch_order='Reuse all143 source outputs; unfinished structured/direct cells, then unfinished bounded raw-direct visual iterations',recovery_authorization=str(N/'AUTHORIZATION_V2.json'),original_run=str(OLD),original_ledger_bytes=(OLD/'ALL_REQUESTS.jsonl').stat().st_size,original_ledger_sha256=sha(OLD/'ALL_REQUESTS.jsonl'),retryable_empty_terminal_max_physical_attempts=3)
    save(N/'PROTOCOL.json',protocol)
    save(N/'METHOD_FREEZE.json',dict(method='unchanged mobile_feedback_v17',implementation=read(OLD/'METHOD_FREEZE.json')['implementation'],original_runner=read(OLD/'METHOD_FREEZE.json')['runner'],recovery_runner={str(f):sha(f) for f in Path(__file__).parent.glob('*.py')},created=now()))
    count=validate_history()
    save(N/'PREPARED.json',dict(passed=True,original_artifacts_verified=count,exact_terminal_rows_reused=sum(r['status'] in TERMINAL for r in original),source_pages_reused=143,original_rows=1596,new_model_calls=0,ledger_prefix_exact=True,scheduled_start=START.isoformat(),deadline=END.isoformat(),created=now()))
    print(json.dumps(read(N/'PREPARED.json')))

def collect():return engine().collect()

def coordinate(phase):
    procs=[]
    for i in range(6):
        log=(N/f'{phase}-{i}.log').open('x')
        procs.append(subprocess.Popen([str(PY),'-u','-m',MODULE,phase,str(i)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT));log.close()
    save(N/'ACTIVE_HANDOFF.json',dict(status=phase,pid=os.getpid(),worker_pids=[p.pid for p in procs],run_root=str(N),original_run=str(OLD),scope=228,deadline=END.isoformat(),updated=now()))
    while any(p.poll() is None for p in procs):
        if any(p.poll() not in (None,0) for p in procs) and not (N/'DISPATCH_STOP.json').exists():save(N/'DISPATCH_STOP.json',dict(error='WORKER_STOP_PRESERVED',phase=phase,updated=now()))
        rows=collect();save(N/'PROGRESS.json',dict(status=phase,terminal_rows=sum(r['status'] in TERMINAL for r in rows),total_rows=len(rows),updated=now()));time.sleep(10)
    assert all(p.returncode==0 for p in procs),'WORKER_STOP_PRESERVED'

def finish():
    rows=collect();original={(r['page'],r['arm']):r for r in read(N/'ORIGINAL_ROWS.json')}
    ix={(r['page'],r['arm']):r for r in rows}
    events=[json.loads(l) for l in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()]
    starts=[e for e in events if e['event']=='started']
    for r in rows:
        key=(r['page'],r['arm']);prior=original[key]
        if prior['status'] in TERMINAL:
            assert r==prior,('REUSED_TERMINAL_ROW_CHANGED',key);continue
        stagearm='structured' if r['arm'] in STRUCTURED else r['arm']
        attempted=[e for e in starts if e['stage'].startswith('p'+r['page']+'-'+stagearm+'-')]
        if r['status']=='not_run' and attempted:r.update(status='incomplete',failure_phase='deadline_or_stop_after_attempt',attempted_requests=len(attempted),metrics=None,render_folder=None)
        if r['arm']=='raw_perception_budget' and r['status'] in ['not_run','incomplete'] and ix[r['page'],'raw_perception']['status']=='failed':r.update(status='failed',error='RAW_INITIAL_NOT_RENDERABLE',first_generation_success=False)
        if r['arm'] in ['image_only','raw_perception','raw_perception_budget']:
            initial_arm='raw_perception' if r['arm']=='raw_perception_budget' else r['arm']
            physical=[e for e in starts if e['logical_call']==f'p{r["page"]}-{initial_arm}-initial']
            if len(physical)>1:r.update(first_generation_success=False,initial_physical_attempts=len(physical),initial_transport_retry=True)
    changed=[r for r in rows if original[r['page'],r['arm']]['status'] not in TERMINAL]
    save(N/'MATRIX.json',rows)
    if any(r['status']=='success' for r in changed):
        from paper_pipeline_v1_1.metrics import run as metrics
        save(N/'METRIC_MANIFEST_NEW.json',dict(rows=changed,sources=str(N/'SOURCES.json')))
        measured=metrics(N/'METRIC_MANIFEST_NEW.json',N/'metrics-new')['rows'];ix.update({(r['page'],r['arm']):r for r in measured})
    final=[ix[p,a] for p in PAGES for a in ARMS]
    for r in final:
        if original[r['page'],r['arm']]['status'] in TERMINAL:assert r==original[r['page'],r['arm']]
    save(N/'metrics/RESULTS.json',dict(rows=final,original_run=str(OLD),original_terminal_rows_reused_exactly=True,created=now()))
    save(N/'metrics/PROTOCOL.json',dict(inputs={str(N/'ORIGINAL_ROWS.json'):sha(N/'ORIGINAL_ROWS.json'),**({str(N/'metrics-new/RESULTS.json'):sha(N/'metrics-new/RESULTS.json')} if (N/'metrics-new/RESULTS.json').exists() else {})},metrics_count=14,old_scores_reused_exactly=True))
    save(N/'PROGRESS.json',dict(status='complete_pending_audit' if all(r['status'] in TERMINAL for r in final) else 'paused_pending_audit',rows=1596,terminal_rows=sum(r['status'] in TERMINAL for r in final),updated=now()))

def execute():
    require_dispatch()
    with (N/'coordinator.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert not (N/'STARTED.json').exists(),'DO_NOT_DUPLICATE_OR_RESTART'
        assert (N/'ALL_REQUESTS.jsonl').read_bytes()==(OLD/'ALL_REQUESTS.jsonl').read_bytes(),'NOT_PRISTINE_CONTINUATION'
        validate_history();require_dispatch()
        save(N/'STARTED.json',dict(pid=os.getpid(),start=now(),deadline=END.isoformat()))
        try:coordinate('worker');require_dispatch();coordinate('budget')
        except WindowClosed as exc:save(N/'DEADLINE_STOP.json',dict(reason=str(exc),updated=now()))
        except BaseException as exc:save(N/'RUN_STOP.json',dict(error=type(exc).__name__+':'+str(exc),traceback=traceback.format_exc(),updated=now()));raise
        finally:finish()

if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='prepare':prepare()
    elif mode=='execute':execute()
    elif mode in ['worker','budget']:engine().worker(int(sys.argv[2]),budget=mode=='budget')
    else:raise ValueError(mode)
