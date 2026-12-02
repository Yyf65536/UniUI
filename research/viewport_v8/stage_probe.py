"""Two prespecified local-stage diagnostics per model, one response per stage.

No complete page rerun and no claim of first-pass whole-page performance.
"""
import os, math, fcntl, traceback
from pathlib import Path
from PIL import Image
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v3.errors import parse_json
from viewport_v3_live.client import TerminalBatch
from viewport_v7.deepseek_client_confirmed import Client
from .producer_v4 import request
from .diagnostics_v3 import validate
from .replay import OUT

CASES=[('2',6),('177',2)]
CAP=4  # includes transport attempts, not four generations per stage


def location(model):
    assert model in ('glm-5.3-flash','deepseek-v4.1-flash')
    return OUT/('stage-development-4-'+model)


def prepare(model):
    n=location(model);n.mkdir(exist_ok=False)
    source=read(OUT/'SOURCES.revision2.json');save(n/'SOURCES.json',{p:source[p] for p,_ in CASES})
    plans={}
    for page,index in CASES:
        if model=='glm-5.3-flash':
            path=OUT/f'development-3-{model}/page-{page}/shallow.json'
        else:
            path=ROOT/f'outputs/viewport-v7-deepseek-continuation-1-20261105/{model}/page-{page}/shallow.json'
        plans[page]={'shallow':read(path),'origin':str(path),'sha256':sha(path)}
    save(n/'PLANS.json',plans)
    files=list((ROOT/'research').glob('viewport_v*/*.py'))+[n/'SOURCES.json',n/'PLANS.json',
        ROOT/'src/uniui/llm.py',ROOT/'scripts/local_pilot.py']
    for page,_ in CASES:
        e=source[page]
        for key in ['source','native_content','reference']:
            p=Path(e['receipt'][key]);assert sha(p)==e['receipt'][key+'_sha256'];files.append(p)
        p=Path(e['review']['ocr_path']);assert sha(p)==e['review']['ocr_sha256'];files.append(p)
        files.append(Path(plans[page]['origin']))
    save(n/'FREEZE.json',{str(p):sha(p) for p in files})
    save(n/'PROTOCOL.json',{'created':now(),'model':model,'cases':CASES,'physical_cap':CAP,
        'planned_fresh_initial_requests':2,'structural_corrections':0,'sdk_retries':0,
        'connection_attempts_per_identical_request_including_history':3,'backoff_seconds':[5,15],
        'max_output_tokens':16384,'length_retry':False,'other_provider_error':'stop and preserve',
        'purpose':'Targeted diagnostics after empty-container terminal failures; not a full-page run or formal20 result',
        'producer':'viewport_v8.producer_v4','diagnostics':'viewport_v8.diagnostics_v3',
        'prior_shallow_plan':'own-model saved validated shallow; source2 group regions uniformly applied',
        'first_pass_definition':'only this local batch, all its groups; whole-page first-pass remains unmeasured',
        'models_not_ranked':True,'old_results_preserved':True,'same_canonical_constraints':True,
        'budget_scope':'at most8 physical requests across these two model folders, including transport failures',
        'freeze_sha256':sha(n/'FREEZE.json')})
    save(n/'PROGRESS.json',{'status':'prepared','pid':None,'cases':[]})


def verify(n):
    assert all(sha(p)==h for p,h in read(n/'FREEZE.json').items()),'FREEZE_CHANGED'


def run(model):
    n=location(model)
    with (n/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);verify(n)
        progress=read(n/'PROGRESS.json');assert progress['status']=='prepared'
        progress.update(status='running',pid=os.getpid());save(n/'PROGRESS.json',progress)
        client=None
        try:
            client=Client(n,model,cap=CAP)
            for page,index in CASES:
                e=read(n/'SOURCES.json')[page];groups=e['preflight']['groups'][(index-1)*3:index*3]
                sh=read(n/'PLANS.json')[page]['shallow'];ids={g['id'] for g in groups}
                sh=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids]);assert {g['id'] for g in sh['groups']}==ids
                d=n/f'page-{page}-local-{index:02d}';d.mkdir();images=[('canonical application viewport',Path(e['receipt']['reference']))]
                with Image.open(e['receipt']['reference']) as im:
                    for g in groups:
                        box=g['box'];p=d/(g['id']+'.png')
                        im.crop([math.floor(box[0]),math.floor(box[1]),math.ceil(box[2]),math.ceil(box[3])]).save(p)
                        images.append((g['id']+' canonical crop',p))
                body,bindings=request(model,'local',e,groups,images,sh)
                try:
                    text,raw=client.call(f'p{page}-local{index}-v1',body,bindings)
                    (d/'v1.txt').write_text(text);value,errors=parse_json(text,'local')
                    result={'pipeline_valid':False,'raw_wire_valid':False,'issues':errors}
                    if not errors:result=validate(value,groups,sh,e)
                except TerminalBatch as error:
                    result={'pipeline_valid':False,'raw_wire_valid':False,'terminal':str(error),'issues':[]}
                save(d/'RESULT.json',result)
                row={'page':page,'local_index':index,'raw_wire_valid':result['raw_wire_valid'],
                     'pipeline_valid':result['pipeline_valid'],'result':str(d/'RESULT.json')}
                progress['cases'].append(row);save(n/'PROGRESS.json',progress)
                print(model,page,index,'raw',row['raw_wire_valid'],'pipeline',row['pipeline_valid'],flush=True)
            verify(n);progress['status']='completed'
        except Exception as error:
            progress.update(status='stopped',error=type(error).__name__+':'+str(error))
            save(n/'LOCAL_STOP.json',{'error':progress['error'],'traceback':traceback.format_exc()});raise
        finally:
            if client:client.close()
            progress['pid']=None;save(n/'PROGRESS.json',progress)


if __name__=='__main__':
    import sys
    action,model=sys.argv[1:]
    {'prepare':prepare,'run':run}[action](model)
