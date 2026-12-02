"""Complete only the missing DeclarUI RN pages on the fixed mobile228 cohort."""
import fcntl
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from mobile_declarui60_v1.common import ROOT, MODEL, read, save, sha

N = ROOT / 'outputs/mobile-declarui228-rn-20261124'
OLD = ROOT / 'outputs/mobile228-feedback-v17-continuation-1-20261117'
PILOTS = [ROOT/'outputs/mobile-declarui20-v1-20261119', ROOT/'outputs/mobile-declarui60-v1-20261124']
TZ = ZoneInfo('Asia/Shanghai')
START = datetime(2026,11,24,18,tzinfo=TZ)
END = datetime(2026,11,25,9,tzinfo=TZ)
PY = ROOT/'.local/perceptual-metrics-venv/bin/python'
PP = 'research:src:.local/viewport-v3-deps'
PERCEPTION_PP = PP + ':.local/declarui-deps:external/DeclarUI/Scripts/data_preprocess/component_extraction/GroundingDINO-main:external/DeclarUI/Scripts/data_preprocess/component_extraction/lang-segment-anything'
def state(status, **details):
    save(N/'ACTIVE_HANDOFF.json',dict(status=status,pid=os.getpid(),updated=datetime.now(TZ).isoformat(),**details))

def stage():
    sources=read(OLD/'SOURCES.json')
    assert set(sources)=={str(i) for i in range(1,229)}
    reused={}
    for parent in PILOTS:
        saved=read(parent/'SOURCES.json')
        for row in read(parent/'metrics/RESULTS.json')['rows']:
            p=row['page']
            assert row['arm']=='declarui' and p not in reused and row['status'] in ('success','failed')
            for k in ('source_sha256','native_content_sha256','reference_sha256','canvas'):
                assert saved[p]['receipt'][k]==sources[p]['receipt'][k]
            if row['status']=='success':
                assert sha(Path(row['render_folder'])/'render/GeneratedScreen.png')==row['image_sha256']
            reused[p]=row
    missing=sorted(set(sources)-set(reused),key=int)
    assert len(missing)==148
    save(N/'REUSE.json',reused)
    save(N/'SOURCES.json',sources)
    save(N/'PLAN.json',dict(missing=missing,reused=sorted(reused,key=int),start=START.isoformat(),end=END.isoformat(),model=MODEL,
         historical_full=str(OLD/'metrics/RESULTS.json'),historical_sha256=sha(OLD/'metrics/RESULTS.json'),
         physical_cap=900,case_selection='After closure select typical, favorable and unfavorable paired layout differences plus a failed-render case. Record page IDs and selection rule.'))
    for i in range(2):
        target=N/'workers'/str(i)/'expo'
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.exists():subprocess.run(['cp','-cR',str(PILOTS[1]/'workers'/str(i)/'expo'),str(target)],check=True)
    (N/'ocr-runtime').mkdir(exist_ok=True)
    shutil.copyfile(PILOTS[1]/'OFFICIAL_PROTOCOL.json',N/'OFFICIAL_PROTOCOL.json')

def perceive():
    from mobile_flutter60_v1 import perception
    perception.N=N
    perception.PAGES=read(N/'PLAN.json')['missing']
    perception.SOURCES=N/'SOURCES.json'
    perception.main()

def freeze():
    plan=read(N/'PLAN.json')
    parent=read(PILOTS[1]/'PROTOCOL.json')
    bindings={f:h for f,h in parent['input_bindings'].items() if any(s in f for s in ('/research/','/renderers/','/src/','/external/'))}
    for f,h in bindings.items():assert sha(f)==h,f
    binary=(ROOT/'.local/evaluation-vision-ocr-v1').resolve()
    for f in (binary,Path(__file__).resolve(),N/'PLAN.json',N/'SOURCES.json',N/'OFFICIAL_PROTOCOL.json',N/'REUSE.json',N/'PERCEPTION_COMPLETE.json'):
        bindings[str(f)]=sha(f)
    count=0
    for p in plan['missing']:
        path=N/'perception'/p/'RESULT.json'
        entry=read(path)
        assert sha(entry['source'])==entry['source_sha256']
        assert all(sha(c['path'])==c['sha256'] for c in entry['crops'])
        count+=max(1,math.ceil(len(entry['crops'])/9))
    save(N/'PROTOCOL.json',dict(run_root=str(N),pages=plan['missing'],models=[MODEL],physical_cap=plan['physical_cap'],logical_cap=count+4*148,
        length_ladders=parent['length_ladders'],input_bindings=bindings,official_protocol=str(N/'OFFICIAL_PROTOCOL.json'),sdk_retries=0,
        time_window={'start':START.isoformat(),'end':END.isoformat()},component_batches=count))

def generate():
    from mobile_declarui60_v1 import client,run,prompts
    plan=read(N/'PLAN.json')
    run.N=prompts.N=client.N=N
    run.PAGES=client.PAGES=plan['missing']
    client.START,client.END=START,END
    # Validate every input actually dispatched, including image bytes.
    original=client.Client.call
    def bound_call(self,stage,body,images,*args,**kwargs):
        for image in images:
            assert sha(image['path'])==image['sha256']
        return original(self,stage,body,images,*args,**kwargs)
    client.Client.call=bound_call
    run.main()

def finish():
    from mobile_declarui60_v1 import ocr_runtime
    from viewport_v8.measure_available_v3 import run as score
    from mobile_flutter20_v1.report import METRICS
    ocr_runtime.N=N
    ocr_runtime.R=N/'ocr-runtime'
    ocr_runtime.install()
    plan=read(N/'PLAN.json')
    assert sha(OLD/'metrics/RESULTS.json')==plan['historical_sha256']
    fresh=read(N/'GENERATION_COMPLETE.json')['rows']
    assert {r['page'] for r in fresh}==set(plan['missing'])
    save(N/'MANIFEST.json',dict(rows=fresh,sources=str(N/'SOURCES.json')))
    measured=score(N/'MANIFEST.json',N/'metrics')['rows']
    rows=list(read(N/'REUSE.json').values())+measured+read(OLD/'metrics/RESULTS.json')['rows']
    ix={(r['arm'],r['page']):r for r in rows}
    assert len(ix)==len(rows)==228*8
    arms=['full','declarui','image_only']; pages=list(map(str,range(1,229)))
    def good(a,p,m):
        r=ix[a,p]
        return r['status']=='success' and type(r['metrics'].get(m)) in (float,int) and math.isfinite(r['metrics'][m])
    summary={}
    for m in METRICS:
        ps=[p for p in pages if all(good(a,p,m) for a in arms)]
        summary[m]=dict(n=len(ps),means={a:statistics.mean(ix[a,p]['metrics'][m] for p in ps) if ps else None for a in arms})
    counts={a:dict(Counter(ix[a,p]['status'] for p in pages)) for a in arms}
    es=[json.loads(l) for l in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()]
    starts=Counter(e['request_id'] for e in es if e['event']=='started')
    assert starts==Counter(e['request_id'] for e in es if e['event'] in ('failed','completed')) and len(starts)<=plan['physical_cap']
    save(N/'COMPARISON_ROWS.json',dict(rows=rows)); save(N/'SUMMARY.json',dict(status_counts=counts,common=summary,reused_pages=80,fresh_pages=148,physical_requests=len(starts)))
    m='text_box_iou_coverage'
    ranked=sorted((ix['full',p]['metrics'][m]-ix['declarui',p]['metrics'][m],p) for p in pages if good('full',p,m) and good('declarui',p,m))
    cases=[dict(selection=role,page=p,delta_iou=d) for role,(d,p) in zip(('smallest','median','largest'),(ranked[0],ranked[len(ranked)//2],ranked[-1]))]
    for p in pages:
        if any(ix[a,p]['status']=='failed' for a in arms):
            cases.append(dict(selection='first page with failed arm',page=p));break
    for case in cases:
        p=case['page'];case['reference']=read(N/'SOURCES.json')[p]['receipt']['reference']
        case['outputs']={a:dict(status=ix[a,p]['status'],render_folder=ix[a,p].get('render_folder')) for a in arms}
    save(N/'CASE_STUDY_CANDIDATES.json',cases)
    state('complete',summary=str(N/'SUMMARY.json'),cases=str(N/'CASE_STUDY_CANDIDATES.json'))

def child(mode,pp):
    with (N/(mode+'.log')).open('a') as log:
        subprocess.run([str(PY),'-u','-m','mobile_declarui228_night.job',mode],cwd=ROOT,
            env=dict(os.environ,PYTHONPATH=pp,PYTHONDONTWRITEBYTECODE='1'),stdout=log,stderr=subprocess.STDOUT,check=True)

def coordinate():
    N.mkdir(exist_ok=True)
    with (N/'coordinator.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            assert not (N/'ALL_REQUESTS.jsonl').exists()
            state('checking_reuse')
            stage()
            state('local_perception',missing=148,start=START.isoformat(),deadline=END.isoformat())
            child('perceive',PERCEPTION_PP)
            freeze()
            state('waiting_for_night',start=START.isoformat(),deadline=END.isoformat())
            while datetime.now(TZ)<START:time.sleep(min(60,(START-datetime.now(TZ)).total_seconds()))
            child('generate',PP)
            child('finish',PP)
        except BaseException as exc:
            state('stopped',detail=str(exc))
            raise
if __name__=='__main__':
    {'coordinate':coordinate,'perceive':perceive,'generate':generate,'finish':finish}[sys.argv[1]]()
