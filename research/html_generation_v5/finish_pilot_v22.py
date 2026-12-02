"""Offline acceptance of the V22 pilot; no API calls or automatic expansion."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
from viewport_v4.common import ROOT,read,save,sha


def finish(node):
    run=ROOT/'outputs/html20-v22-joint-typography-20261110';review=ROOT/'outputs/html20-v22-review-20261110'
    review.mkdir(exist_ok=True);logs=review/'logs';logs.mkdir(exist_ok=True)
    native=ROOT/'outputs/html20-v22-pilot-native-20261110';viewer=ROOT/'outputs/html20-v22-pilot-acceptance-20261110'
    protocol=read(run/'PROTOCOL.json');plan=read(run/'DEVELOPMENT_PLAN.json')
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    assert all(sha(f)==h for f,h in plan['helper_bindings'].items())
    assert sha(plan['baseline'])==plan['baseline_sha256']
    assert all((run/m/a/f'page-{p}'/'RESULT.json').exists() for m in protocol['models'] for p in plan['pilot_pages'] for a in ['raw','generated','full','direct_initial','direct_groups'])
    def call(label,args):
        log=logs/(label+'.log')
        with log.open('a') as stream:subprocess.run(args,cwd=ROOT,check=True,stdout=stream,stderr=subprocess.STDOUT)
        print(label+' complete',flush=True)
    def module(label,mod,*args):call(label,[sys.executable,'-m','html_generation_v5.'+mod,*map(str,args)])
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs=[pool.submit(module,'requests','review_v22','audit',run,review,'pilot'),pool.submit(module,'native','native_check_v22',run,native,node)]
        module('collect','review_v22','collect',run,review,'pilot')
        call('metrics',[sys.executable,str(ROOT/'outputs/html-paper-v1-matched-metrics-20261109/measure_html.py'),str(review/'pilot_INPUT.json'),str(review/'pilot')])
        module('summary','review_v22','summarize',run,review,'pilot')
        summary=review/'pilot_SUMMARY.json'
        module('provenance','provenance_v22',run,summary,review/'PILOT_PROVENANCE.json')
        module('selection','select_pilot_v22',run,summary,ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json')
        for job in jobs:job.result()
    audit=read(review/'pilot_AUDIT.json');n=read(native/'SUMMARY.json');s=read(summary)
    assert not audit['inflight'] and len(s['rows'])==45 and len(s['pending'])==255
    assert n['passed']==n['checked']
    module('viewer','gallery_pilot_v22',summary,viewer)
    call('viewer_qa',[node,str(ROOT/'research/html_generation_v5/check_gallery_pilot_v22.cjs'),str(summary),str(viewer)])
    files=[summary,review/'pilot_AUDIT.json',review/'PILOT_PROVENANCE.json',run/'PILOT_SELECTION.json',native/'SUMMARY.json',viewer/'QA.json']
    save(run/'PILOT_CLOSURE.json',dict(status='complete_pending_manual_visual_review',pages=plan['pilot_pages'],
        observed_cells=45,rendered_cells=sum(r['render_status']=='rendered' for r in s['rows']),
        expand_same20=read(run/'PILOT_SELECTION.json')['expand_same20'],new_physical_calls=audit['new_physical_calls'],
        native_typechecked=n['checked'],native_rendered=False,inflight=[],bindings={str(f):sha(f) for f in files}))
    print('V22 pilot closed; manual visual review and gate decision remain.',flush=True)


if __name__=='__main__':finish(sys.argv[1])
