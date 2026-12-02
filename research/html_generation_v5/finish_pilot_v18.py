"""Close the declared content-frame pilot without making or scheduling API requests."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import fcntl
import subprocess
import sys
import time
from viewport_v4.common import ROOT, read, save, sha


def finish(node):
    run=ROOT/'outputs/html20-v18-content-frame-20261110'
    review=ROOT/'outputs/html20-v18-review-20261110'; review.mkdir(exist_ok=True)
    native=ROOT/'outputs/html20-v18-pilot-native-typography-20261110'
    overlaps=ROOT/'outputs/html20-v18-pilot-overlap-review-20261110'
    viewer=ROOT/'outputs/html20-v18-pilot-acceptance-20261110'
    logs=review/'pilot_offline_logs'; logs.mkdir(exist_ok=False)
    with (review/'pilot_finish.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        deadline=time.monotonic()+7200
        while not (run/'SUMMARY.json').exists():
            if (run/'PREFLIGHT_CLOSURE.json').exists():
                print('Wire preflight stopped; no full pilot was scheduled. Preserve the partial closure.',flush=True)
                return
            if time.monotonic()>deadline: raise TimeoutError('Pilot producer did not close')
            time.sleep(10)
        protocol=read(run/'PROTOCOL.json'); plan=read(run/'DEVELOPMENT_PLAN.json'); pages=plan['pilot_pages']
        assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
        assert all((run/m/a/f'page-{p}'/'RESULT.json').exists() for m in protocol['models'] for p in pages for a in ['raw','generated','full','direct_initial','direct_groups'])
        def call(label,args):
            with (logs/(label+'.log')).open('x') as stream:
                subprocess.run(args,cwd=ROOT,check=True,stdout=stream,stderr=subprocess.STDOUT)
            print(label+' complete',flush=True)
        def module(label,module,*args):
            call(label,[sys.executable,'-m','html_generation_v5.'+module,*map(str,args)])
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs=[pool.submit(module,'requests','review_v17','audit',run,review,'pilot'),
                  pool.submit(module,'native','native_check_v17',run,native,node),
                  pool.submit(module,'overlaps','overlap_review_v12',run,overlaps,node)]
            module('collection','review_v17','collect',run,review,'pilot')
            call('metrics',[sys.executable,str(ROOT/'outputs/html-paper-v1-matched-metrics-20261109/measure_html.py'),str(review/'pilot_INPUT.json'),str(review/'pilot')])
            module('summary','review_v17','summarize',run,review,'pilot')
            summary=review/'pilot_SUMMARY.json'
            module('provenance','pilot_provenance_v17',run,summary,review/'PILOT_PROVENANCE.json')
            module('transport','transport_audit_v18',run,review/'PILOT_TRANSPORT_AUDIT.json')
            module('selection','select_pilot_v18',run,summary,ROOT/'outputs/html20-v14-review-20261110/complete_SUMMARY.json')
            for job in jobs: job.result()
        paths=[summary,review/'pilot_AUDIT.json',review/'PILOT_PROVENANCE.json',run/'PILOT_SELECTION.json',native/'SUMMARY.json',overlaps/'SUMMARY.json',run/'DEVELOPMENT_PLAN.json']
        s,a,p,selection,n,o,_=map(read,paths)
        unrun=set(protocol['pages'])-set(pages)
        assert len(s['rows'])==45 and len(s['pending'])==255
        assert all(x[1] in unrun for x in s['pending']) and not a['inflight']
        assert p['status']=='passed'
        assert n['checked']==sum(r['arm']=='full' and r['render_status']=='rendered' for r in s['rows'])
        assert len(n['pending'])==51 and all(x[1] in unrun for x in n['pending'])
        assert len(o['rows'])==18 and len(o['pending'])==102 and all(x[1] in unrun for x in o['pending'])
        closure=run/'PILOT_CLOSURE.json'; assert not closure.exists()
        save(closure,dict(status='complete_development3',pages=pages,other17_intentionally_unrun=sorted(unrun),
                          observed_cells=45,rendered_cells=sum(r['render_status']=='rendered' for r in s['rows']),
                          expand_same20=selection['expand_same20'],physical_calls=a['physical_calls_in_run'],new_physical_calls=a['new_physical_calls'],
                          native_typechecked=n['checked'],native_typecheck_passed=n['passed'],native_rendered=False,
                          inflight=[],bindings={str(f):sha(f) for f in paths+[review/'PILOT_TRANSPORT_AUDIT.json']}))
        module('viewer','gallery_pilot_v18',summary,viewer)
        call('viewer_qa',[node,str(ROOT/'research/html_generation_v5/check_gallery_pilot_v18.cjs'),str(summary),str(viewer)])
        save(review/'PILOT_OFFLINE_COMPLETION.json',dict(status='complete_pending_manual_visual_review',new_api_calls=0,
                    expand_same20=selection['expand_same20'],bindings={str(f):sha(f) for f in [Path(__file__).resolve(),closure,summary,viewer/'QA.json']}))
        print('Pilot closed. Inspect viewer, then follow the predeclared gate; no automatic API expansion.',flush=True)


if __name__=='__main__':
    finish(sys.argv[1])
