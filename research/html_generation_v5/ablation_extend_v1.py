"""Execution-only wrapper: retain pilot outcomes and run the frozen remainder."""
import argparse,fcntl,os
from datetime import datetime,timezone
from viewport_v4.common import ROOT,read,save,sha
from .ablation_factorial_v2 import run,MODELS
from .ablation_audit_v1 import audit
from .ablation_controls_v2 import NODE,PILOT

def main(name,review):
    root=ROOT/f'outputs/html20-ablation-{name}-v2-20261110'
    proof=read(review)
    assert proof['status']=='technical_gate_passed_expand_uniformly'
    assert not read(root/'PROVIDER_STATUS.json')['stopped_models']
    with (root/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        audit(root,closed=True)
        pages=[p for p in read(root/'PROTOCOL.json')['pages'] if p not in PILOT]
        record=dict(pid=os.getpid(),started_utc=datetime.now(timezone.utc).isoformat(),review=str(review),review_sha256=sha(review),pages=pages,completed_chunks=[],status='running')
        save(root/'EXTENSION_LAUNCH.json',record)
        for i in range(0,len(pages),4):
            chunk=pages[i:i+4]
            run(root,NODE,chunk,MODELS)
            stopped=read(root/'PROVIDER_STATUS.json')['stopped_models']
            record.update(updated_utc=datetime.now(timezone.utc).isoformat(),stopped_models=stopped)
            record['completed_chunks'].append(chunk)
            if stopped:
                record['status']='provider_stopped';save(root/'EXTENSION_LAUNCH.json',record);return
            save(root/'EXTENSION_LAUNCH.json',record)
        audit(root,closed=True)
        record.update(status='all20_closed',updated_utc=datetime.now(timezone.utc).isoformat());save(root/'EXTENSION_LAUNCH.json',record)

if __name__=='__main__':
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('name',choices=['g1c1','g1c0','g0c1','g0c0']);p.add_argument('review',type=Path);a=p.parse_args();main(a.name,a.review.resolve())
