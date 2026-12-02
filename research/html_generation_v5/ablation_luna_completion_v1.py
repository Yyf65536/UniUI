"""Finish untouched Luna pages while third-party models await account funding."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,fcntl,os
from viewport_v4.common import read,save,sha
from .ablation_factorial_v2 import run
from .ablation_controls_v2 import NODE
from .ablation_audit_v1 import audit

def main(root):
    with (root/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        audit(root,closed=True)
        status=read(root/'PROVIDER_STATUS.json')
        assert 'gpt-5.6-luna' not in status['stopped_models']
        p=read(root/'PROTOCOL.json');model='gpt-5.6-luna'
        pages=[page for page in p['pages'] if not (root/model/'full'/f'page-{page}/RESULT.json').exists()]
        for page in pages:assert not list((root/model/'groups'/page).glob('**/FIRST.json')), 'Only untouched pages may run here'
        record=dict(pid=os.getpid(),status='running',pages=pages,model=model,started_utc=datetime.now(timezone.utc).isoformat(),
            original_provider_stop=status,protocol_sha256=sha(root/'PROTOCOL.json'),no_third_party_requests=True,
            policy='Preserve every existing outcome. Finish only previously unstarted Luna pages under the same frozen protocol.')
        save(root/'LUNA_COMPLETION.json',record)
        try:
            if pages:run(root,NODE,pages,[model])
            audit(root,closed=True);record.update(status='luna20_closed',updated_utc=datetime.now(timezone.utc).isoformat())
        finally:
            save(root/'PROVIDER_STATUS.json',status)
            save(root/'LUNA_COMPLETION.json',record)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('root',type=Path);v=a.parse_args();main(v.root.resolve())
