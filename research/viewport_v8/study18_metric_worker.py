"""Offline measurement of completed frozen DSL artifacts while generation runs.

No model calls, renderer access, generated-code execution, or MATRIX mutations.
Shared-runner direct/common captures remain a later serialized phase.
"""
import fcntl
import hashlib
import json
import os
import subprocess
import time
import traceback
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
N=ROOT/'outputs/viewport-v8-repair-ablation-20261105/fixed20-within-model-study-18-inputbinding1'
WORK=N/'offline-metric-worker'


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()
def save(p,value):
    p=Path(p);temporary=p.with_suffix(p.suffix+'.tmp')
    temporary.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    temporary.replace(p)


def verify_result(path,expected):
    result=read(path);rows=result['rows'];assert len(rows)==len(expected)==4
    by_arm={r['arm']:r for r in rows};assert len(by_arm)==4
    for cell in expected:
        row=by_arm[cell['arm']]
        assert row['model']==cell['model'] and row['page']==cell['page']
        assert row['render_folder']==cell['render_folder']
        assert row['image_sha256']==sha(Path(cell['render_folder'])/'render/GeneratedScreen.png')
        assert len(row['metrics'])==14
    for p,h in read(path.parent/'PROTOCOL.json')['inputs'].items():assert sha(p)==h
    return rows


def run():
    WORK.mkdir(exist_ok=True)
    with (WORK/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert not (WORK/'PROGRESS.json').exists(),'inspect existing worker outcome before any continuation'
        state={'status':'running','pid':os.getpid(),'created':now(),'new_api_calls':0,'new_renders':0,'completed_model_pages':[]}
        save(WORK/'PROGRESS.json',state);completed={};attempted=set()
        config={'code':str(Path(__file__).resolve()),'code_sha256':sha(__file__),
            'metric_module':str(ROOT/'research/viewport_v8/measure_available_v3.py'),
            'metric_module_sha256':sha(ROOT/'research/viewport_v8/measure_available_v3.py'),
            'study_protocol_sha256':sha(N/'PROTOCOL.json'),'no_shared_renderer_use':True}
        save(WORK/'CONFIG.json',config)
        try:
            while True:
                state['last_observation']=now();generation=read(N/'PROGRESS.json');matrix=read(N/'MATRIX.json')
                ready={}
                for row in matrix:
                    if row['arm']!='direct_rn' and row['availability']=='evaluable_pending_metrics':
                        ready.setdefault((row['model'],row['page']),[]).append(row)
                for key,cells in ready.items():
                    if key in completed:continue
                    assert len(cells)==4
                    # Reuse only previously completed metric work with exact
                    # source/output hashes; this is not selection by score.
                    found=[]
                    for path in (N/'metric-batches').glob('*/RESULTS.json'):
                        rows=read(path)['rows']
                        if len(rows)==4 and all((r['model'],r['page'])==key for r in rows):found.append(path)
                    assert len(found)<=1,'DUPLICATE_METRIC_BATCH_INSPECT'
                    if found:
                        target=found[0];verify_result(target,cells)
                    else:
                        assert key not in attempted;attempted.add(key)
                        model,page=key;stem=model+'-page'+page
                        base=N/'metric-batches';base.mkdir(exist_ok=True)
                        manifest=base/(stem+'-inputs.json');dest=base/(stem+'-results')
                        assert not manifest.exists() and not dest.exists(),'preserve unfinished batch for versioned local repair'
                        save(manifest,{'sources':str(N/'SOURCES.json'),'rows':cells})
                        cmd=[str(ROOT/'.local/perceptual-metrics-venv/bin/python'),'-m','viewport_v8.measure_available_v3',str(manifest),str(dest)]
                        env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONPATH='src:research')
                        state['current_batch']={'model':model,'page':page};save(WORK/'PROGRESS.json',state)
                        with (base/(stem+'.log')).open('x') as log:
                            proc=subprocess.run(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=300)
                        assert proc.returncode==0,('METRIC_BATCH_FAILED',model,page,proc.returncode)
                        target=dest/'RESULTS.json';verify_result(target,cells)
                    completed[key]=str(target)
                    state['completed_model_pages']=[{'model':m,'page':p,'result':v} for (m,p),v in completed.items()]
                    save(WORK/'PROGRESS.json',state)
                    print('offline metrics',key,'four arms complete',flush=True)
                save(WORK/'PROGRESS.json',state)
                if generation['status']!='running':
                    state['generation_terminal_status']=generation['status'];state['status']='finished_available_DSL_metrics'
                    break
                # This worker only observes exact local study artifacts; it is
                # not a recurring app automation and cannot start generation.
                time.sleep(5)
        except Exception as exc:
            state.update(status='stopped',error=type(exc).__name__+':'+str(exc))
            save(WORK/'STOP.json',{'created':now(),'error':state['error'],'traceback':traceback.format_exc()});raise
        finally:
            state['pid']=None;save(WORK/'PROGRESS.json',state)


if __name__=='__main__':run()
