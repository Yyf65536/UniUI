"""Resume G1C1 provider-interrupted slots without resampling valid outcomes."""
from pathlib import Path
from datetime import datetime,timezone
import fcntl,json,os,shutil
from viewport_v4.common import ROOT,read,save,sha
from .ablation_factorial_v2 import run,MODELS
from .ablation_audit_v1 import audit
from .ablation_controls_v2 import NODE,PILOT

OLD=ROOT/'outputs/html20-ablation-g1c1-v2-20261110'
DIAG=ROOT/'outputs/html20-ablation-parameter-diagnostic-g1c1-v2-20261110'
OUT=ROOT/'outputs/html20-ablation-g1c1-recovery-v2-20261110'
MODEL='glm-5.3-flash'

def archive(path):
    if path.exists():
        dest=OUT/'historical-interrupted-results'/path.relative_to(OUT)
        dest.parent.mkdir(parents=True,exist_ok=True)
        path.rename(dest)

def prepare():
    with (OLD/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        launch=read(OLD/'EXTENSION_LAUNCH.json');assert launch['status']=='provider_stopped'
        audit(OLD,closed=True)
        assert read(DIAG/'RESULT.json')['status']=='recoverable'
        folder=OLD/MODEL/'groups/2140/html/g05'
        old=[json.loads(s) for s in (folder/'requests.jsonl').read_text().splitlines()]
        diag=[json.loads(s) for s in (DIAG/'requests.jsonl').read_text().splitlines()]
        starts=[e for e in old+diag if e['event']=='started' and e['logical_call']=='p2140-html5-v1']
        assert len(starts)<=3 and len({e['body_sha256'] for e in starts})==1
        assert diag[-1]['event']=='completed' and diag[-1]['outcome']=='success'
        shutil.copytree(OLD,OUT)
        protocol=read(OLD/'PROTOCOL.json');shutil.copy2(OLD/'PROTOCOL.json',OUT/'HISTORICAL_PROTOCOL.json')
        protocol['recovery']=dict(original_root=str(OLD),original_protocol_sha256=sha(OLD/'PROTOCOL.json'),
            diagnosis=str(DIAG/'RESULT.json'),diagnosis_sha256=sha(DIAG/'RESULT.json'),original_failure_retained=True,
            task_wire_body_unchanged=True,original_plus_diagnostic_attempts=len(starts),
            selection='Resume only provider-interrupted slots and dependent renders. No valid sample or structural failure resampled.')
        for f in [OLD/'PROTOCOL.json',DIAG/'RESULT.json',DIAG/'requests.jsonl',Path(__file__).resolve()]:protocol['input_bindings'][str(f)]=sha(f)
        save(OUT/'PROTOCOL.json',protocol)
        for name in ['PROVIDER_STATUS.json','EXTENSION_LAUNCH.json','CLOSED_AUDIT.json']:(OUT/name).rename(OUT/('HISTORICAL_'+name))
        folder=OUT/MODEL/'groups/2140/html/g05'
        (folder/'STOP.json').rename(folder/'HISTORICAL_STOP.json')
        with (folder/'requests.jsonl').open('a') as f:
            for e in diag:f.write(json.dumps(e,ensure_ascii=False)+'\n')
        invalid_initial=set();final_renders=set();resumed=[]
        for f in list((OUT/MODEL/'groups').glob('*/*/*/FIRST.json')):
            value=read(f)
            if value['status']=='failed' and str(value.get('reason','')).startswith('StopRun:'):
                page,arm,gid=f.parent.parts[-3:]
                assert (page,arm,gid)==('2140','html','g05')
                invalid_initial.add((page,arm));resumed.append(str(f.relative_to(OUT)))
                f.rename(f.with_name('HISTORICAL_FIRST.json'))
        for f in list((OUT/MODEL/'groups').glob('*/*/*/FINAL.json')):
            value=read(f);page,arm,gid=f.parent.parts[-3:]
            if (page,arm) in invalid_initial or str(value.get('correction_error','')).startswith('StopRun:'):
                final_renders.add((page,arm));resumed.append(str(f.relative_to(OUT)))
                f.rename(f.with_name('HISTORICAL_FINAL.json'))
        for page,arm in invalid_initial:
            archive(OUT/MODEL/('raw' if arm=='dsl' else 'direct_initial')/f'page-{page}')
        for page,arm in final_renders:
            archive(OUT/MODEL/('generated' if arm=='dsl' else 'direct_groups')/f'page-{page}')
            if arm=='dsl':archive(OUT/MODEL/'full'/f'page-{page}')
        completed={p for chunk in launch['completed_chunks'] for p in chunk}|set(PILOT)
        save(OUT/'RECOVERY_PREPARED.json',dict(protocol_sha256=sha(OUT/'PROTOCOL.json'),
            remaining_pages=[p for p in protocol['pages'] if p not in completed],
            resumed_pages=[p for p in protocol['pages'] if p in {p for p,a in final_renders|invalid_initial}],
            resumed_slots=resumed,imported_diagnostic_requests=[e['request_id'] for e in diag if e['event']=='started']))
        audit(OUT,closed=True)

def main():
    if not OUT.exists():prepare()
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prepared=read(OUT/'RECOVERY_PREPARED.json');file=OUT/'RECOVERY_LAUNCH.json'
        record=read(file) if file.exists() else dict(status='running',completed_chunks=[],corrections_closed=False)
        record.update(pid=os.getpid(),updated_utc=datetime.now(timezone.utc).isoformat());save(file,record)
        if not record['corrections_closed']:
            run(OUT,NODE,prepared['resumed_pages'],[MODEL])
            assert not read(OUT/'PROVIDER_STATUS.json')['stopped_models']
            record['corrections_closed']=True;save(file,record)
        pages=prepared['remaining_pages']
        for i in range(0,len(pages),4):
            chunk=pages[i:i+4]
            if chunk in record['completed_chunks']:continue
            run(OUT,NODE,chunk,MODELS);stopped=read(OUT/'PROVIDER_STATUS.json')['stopped_models']
            record.update(updated_utc=datetime.now(timezone.utc).isoformat(),stopped_models=stopped);record['completed_chunks'].append(chunk)
            if stopped:
                record['status']='provider_stopped';save(file,record);return
            save(file,record)
        audit(OUT,closed=True);record.update(status='all20_closed',updated_utc=datetime.now(timezone.utc).isoformat());save(file,record)

if __name__=='__main__':main()
