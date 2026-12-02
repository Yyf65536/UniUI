"""Run only fresh HTML pages using the frozen first50 generation functions."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from datetime import datetime,timezone
import argparse,fcntl,json,os
from html50_deepseek_v1 import runner as original
from .common import *
from .client import Client,install
from .offline import freeze


def run(index,pages=None):
    manifest=freeze(index);p=read(manifest);cohort=read(OUT/'COHORT.json');pages=pages or p['pages']
    assert set(pages)<=set(p['pages']) and not set(pages)&set(cohort['retained_pages'])
    original.verify_release(p['release_manifest'],p['release_sha256'])
    cases=read(p['sources']);inputs=read(p['raw_inputs']);minimal=read(OUT/'EVALUATION_CASES.json')
    sources={pg:cases.get(pg,minimal[pg])['entry'] for pg in p['pages']}
    original.Client=Client;install();original.enable_typography();original.enable_compositor()
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (OUT/'PROVIDER_STOP.json').exists():raise RuntimeError('RUN_PROVIDER_STOP')
        events=[json.loads(s) for s in (OUT/'ALL_REQUESTS.jsonl').read_text().splitlines()] if (OUT/'ALL_REQUESTS.jsonl').exists() else []
        closed={e['request_id'] for e in events if e['event'] in ['completed','failed']}
        assert not any(e['event']=='started' and e['request_id'] not in closed for e in events),'INFLIGHT_OR_UNKNOWN_PREVIOUS_REQUEST'
        state=dict(status='running',pid=os.getpid(),batch=index,pages=pages,protocol=str(manifest),started_utc=datetime.now(timezone.utc).isoformat(),scope='HTML only')
        save(OUT/'ACTIVE_RUN.json',state)
        def one(page):
            if (OUT/'PROVIDER_STOP.json').exists():return
            root=OUT/MODEL/f'page-{page}';assert not root.is_symlink();root.mkdir(parents=True,exist_ok=True)
            if page in cases:original.full(cases[page],root,manifest)
            else:
                result=dict(status='failed',reason='source_contract_failed',detail=str(Path(p['preparation'])))
                for arm in ['raw','generated','full']:save_once(root/arm/'RESULT.json',result)
            if (OUT/'PROVIDER_STOP.json').exists():return
            original.controls(cases.get(page,minimal[page]),root,manifest,inputs,sources)
            # Complete the missing diagnostic receipt on terminal initial or
            # first-feedback failures. Never edit a frozen first50 artifact.
            f=root/'raw_perception_feedback/RESULT.json'
            if not f.exists():
                parent=root/'raw_perception_budget/RESULT.json';r=read(parent)
                save(f,dict(status=r['status'] if r['status']!='rendered' else 'failed',reason=r.get('reason','first_feedback_unavailable'),parent_result=str(parent)))
            save(root/'PAGE_CLOSED.json',dict(status='closed',page=page,protocol=str(manifest),html_only=True))
        try:
            with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(one,pages))
            if (OUT/'PROVIDER_STOP.json').exists():raise RuntimeError('RUN_PROVIDER_STOP')
        except BaseException as error:
            save(OUT/'ACTIVE_RUN.json',dict(state,status='stopped_exception',exception=type(error).__name__+':'+str(error),finished_utc=datetime.now(timezone.utc).isoformat()));raise
        save(OUT/'ACTIVE_RUN.json',dict(state,status='batch_closed',finished_utc=datetime.now(timezone.utc).isoformat()))
    print('BATCH_DONE',index,pages,flush=True)


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--index',type=int,required=True);a.add_argument('--pages',nargs='+');v=a.parse_args();run(v.index,v.pages)
