"""Versioned continuation after a bounded, byte-identical GLM parameter retry.

The original stopped run remains immutable. Only its interrupted correction
slots are resumed; completed samples and structural failures are retained.
"""
from pathlib import Path
from datetime import datetime, timezone
import fcntl, json, os, shutil
from viewport_v4.common import ROOT, read, save, sha
from .ablation_factorial_v2 import run, MODELS
from .ablation_audit_v1 import audit
from .ablation_controls_v2 import NODE, PILOT

OLD = ROOT/'outputs/html20-ablation-g0c0-v2-20261110'
DIAG = ROOT/'outputs/html20-ablation-parameter-diagnostic-v1-20261110'
OUT = ROOT/'outputs/html20-ablation-g0c0-recovery-v1-20261110'
MODEL = 'glm-5.3-flash'
PAGES = ['1215', '1915', '391']

def prepare():
    with (OLD/'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert read(OLD/'EXTENSION_LAUNCH.json')['status'] == 'provider_stopped'
        audit(OLD, closed=True)
        result = read(DIAG/'RESULT.json')
        assert result['status'] == 'recoverable'
        original = OLD/MODEL/'groups/391/html/g01'
        old_events = [json.loads(s) for s in (original/'requests.jsonl').read_text().splitlines()]
        diag_events = [json.loads(s) for s in (DIAG/'requests.jsonl').read_text().splitlines()]
        logical = 'p391-html1-geometry-v2'
        starts = [e for e in old_events+diag_events if e['event']=='started' and e['logical_call']==logical]
        assert len(starts) <= 3 and len({e['body_sha256'] for e in starts}) == 1
        assert diag_events[-1]['event']=='completed' and diag_events[-1]['outcome']=='success'
        assert len({e['request_id'] for e in starts}) == len(starts)
        for page in PAGES:
            r = read(OLD/MODEL/f'groups/{page}/html/g01/FINAL.json')
            assert r['status']=='accepted' and r['attempt']==1 and r['correction_attempted']
            assert 'StopRun:' in r['correction_error']
        shutil.copytree(OLD, OUT)
        protocol = read(OLD/'PROTOCOL.json')
        shutil.copy2(OLD/'PROTOCOL.json', OUT/'HISTORICAL_PROTOCOL.json')
        protocol['recovery'] = dict(original_root=str(OLD), original_protocol_sha256=sha(OLD/'PROTOCOL.json'),
            diagnosis=str(DIAG/'RESULT.json'), diagnosis_sha256=sha(DIAG/'RESULT.json'),
            original_failure_retained=True, task_wire_body_unchanged=True,
            original_plus_diagnostic_attempts=len(starts), correction_pages=PAGES,
            selection='Resume interrupted execution only; no metric or quality selection.')
        for f in [OLD/'PROTOCOL.json', DIAG/'RESULT.json', DIAG/'requests.jsonl', Path(__file__).resolve()]:
            protocol['input_bindings'][str(f)] = sha(f)
        save(OUT/'PROTOCOL.json', protocol)
        for name in ['PROVIDER_STATUS.json','EXTENSION_LAUNCH.json','CLOSED_AUDIT.json']:
            (OUT/name).rename(OUT/('HISTORICAL_'+name))
        stopped = OUT/MODEL/'groups/391/html/g01/STOP.json'
        stopped.rename(stopped.with_name('HISTORICAL_STOP.json'))
        with (stopped.parent/'requests.jsonl').open('a') as f:
            for e in diag_events:
                f.write(json.dumps(e, ensure_ascii=False)+'\n')
        for page in PAGES:
            folder = OUT/MODEL/f'groups/{page}/html/g01'
            (folder/'FINAL.json').rename(folder/'HISTORICAL_FINAL.json')
            rendered = OUT/MODEL/f'direct_groups/page-{page}'
            archive = OUT/'historical-interrupted-results'/MODEL/f'page-{page}'
            archive.parent.mkdir(parents=True, exist_ok=True)
            rendered.rename(archive)
        completed = {p for chunk in read(OLD/'EXTENSION_LAUNCH.json')['completed_chunks'] for p in chunk} | set(PILOT)
        remaining = [p for p in protocol['pages'] if p not in completed]
        save(OUT/'RECOVERY_PREPARED.json', dict(protocol_sha256=sha(OUT/'PROTOCOL.json'),
            preserved_completed_pages=[p for p in protocol['pages'] if p in completed], remaining_pages=remaining,
            resumed_corrections=PAGES, imported_diagnostic_requests=[e['request_id'] for e in diag_events if e['event']=='started']))
        audit(OUT, closed=True)

def main():
    if not OUT.exists(): prepare()
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        record_path = OUT/'RECOVERY_LAUNCH.json'
        record = read(record_path) if record_path.exists() else dict(status='running', completed_chunks=[], corrections_closed=False)
        record.update(pid=os.getpid(), updated_utc=datetime.now(timezone.utc).isoformat())
        save(record_path, record)
        if not record['corrections_closed']:
            run(OUT, NODE, PAGES, [MODEL])
            assert not read(OUT/'PROVIDER_STATUS.json')['stopped_models']
            record['corrections_closed']=True; save(record_path, record)
        remaining=read(OUT/'RECOVERY_PREPARED.json')['remaining_pages']
        for i in range(0,len(remaining),4):
            chunk=remaining[i:i+4]
            if chunk in record['completed_chunks']: continue
            run(OUT,NODE,chunk,MODELS)
            stopped=read(OUT/'PROVIDER_STATUS.json')['stopped_models']
            record.update(updated_utc=datetime.now(timezone.utc).isoformat(),stopped_models=stopped)
            record['completed_chunks'].append(chunk)
            if stopped:
                record['status']='provider_stopped';save(record_path,record);return
            save(record_path,record)
        audit(OUT,closed=True)
        record.update(status='all20_closed',updated_utc=datetime.now(timezone.utc).isoformat());save(record_path,record)

if __name__=='__main__': main()
