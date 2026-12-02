"""Finish offline checks for the active producer; never issue model requests."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import fcntl
import subprocess
import sys
import time
from viewport_v4.common import ROOT,read,save,sha


def finish(version,name,node):
    run=ROOT/f'outputs/html20-{version}-{name}-20261110'
    review=ROOT/f'outputs/html20-{version}-review-20261110'
    native=ROOT/f'outputs/html20-{version}-native-typography-20261110'
    overlaps=ROOT/f'outputs/html20-{version}-overlap-review-20261110'
    viewer=ROOT/f'outputs/html20-{version}-acceptance-20261110'
    logs=review/'offline_logs';logs.mkdir(exist_ok=False)
    with (review/'finish.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print('Waiting for active producer SUMMARY; no additional API calls.',flush=True)
        deadline=time.monotonic()+7200
        protocol=read(run/'PROTOCOL.json')
        expected=[run/m/a/f'page-{p}'/'RESULT.json' for m in protocol['models'] for p in protocol['pages']
                  for a in ['raw','generated','full','direct_initial','direct_groups']]
        while not (run/'SUMMARY.json').exists() or not all(f.exists() for f in expected):
            if time.monotonic()>deadline:raise TimeoutError('Producer did not finish; preserve run for inspection.')
            time.sleep(10)
        protocol=read(run/'PROTOCOL.json')
        assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
        assert all((run/m/a/f'page-{p}'/'RESULT.json').exists() for m in protocol['models'] for p in protocol['pages'] for a in ['raw','generated','full','direct_initial','direct_groups'])
        def call(label,args):
            with (logs/(label+'.log')).open('x') as stream:
                subprocess.run(args,cwd=ROOT,check=True,stdout=stream,stderr=subprocess.STDOUT)
            print(label+' complete',flush=True)
        def module(label,module,*args):
            call(label,[sys.executable,'-m','html_generation_v5.'+module,*map(str,args)])
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs=[pool.submit(module,'request_and_render_audit','review_v17','audit',run,review,'complete'),
                pool.submit(module,'native_typechecks','native_check_v17',run,native,node),
                pool.submit(module,'source_distinct_overlaps','overlap_review_v12',run,overlaps,node)]
            module('metric_collection','review_v17','collect',run,review,'complete')
            call('metric_measurements',[sys.executable,str(ROOT/'outputs/html-paper-v1-matched-metrics-20261109/measure_html.py'),str(review/'complete_INPUT.json'),str(review/'complete')])
            module('metric_summary','review_v17','summarize',run,review,'complete')
            summary=review/'complete_SUMMARY.json'
            module('regression_provenance','regression_audit_v15',run,summary,review/'REGRESSION_AUDIT.json')
            module('declared_selection','select_candidate_v18',run,summary,ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json')
            module('generation_changes','generation_change_audit_v15',run,review/'GENERATION_CHANGE_AUDIT.json')
            module('frame_transport','transport_audit_v18',run,review/'TRANSPORT_AUDIT.json')
            for job in jobs:job.result()
        module('closure','close_candidate',run,review,native,overlaps)
        module('viewer','gallery_v18',summary,viewer)
        call('viewer_qa',[node,str(ROOT/'research/html_generation_v5/check_gallery.cjs'),str(summary),str(viewer)])
        save(review/'OFFLINE_COMPLETION.json',dict(status='complete_pending_manual_visual_review',new_api_calls=0,
            run=str(run),viewer=str(viewer/'index.html'),bindings={str(f):sha(f) for f in [Path(__file__).resolve(),run/'CLOSURE.json',summary,viewer/'QA.json']}))
        print('All offline checks complete. Inspect viewer and representative final images before final acceptance.',flush=True)


if __name__=='__main__':
    finish(*sys.argv[1:])
