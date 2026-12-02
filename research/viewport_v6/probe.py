"""Bounded four-page fresh GLM format/budget validation, separate from old results."""
import fcntl,os,traceback
from pathlib import Path
from viewport_v4.common import read,save,sha,now,ROOT
from viewport_v4 import live
from viewport_v5 import run as v5run
from viewport_v5.client_json import Client
from viewport_v3_live.client import TerminalBatch
from .offline import OLD,OUT,repair
from . import producer

PAGES=['159','129','2','177'];CAP=32

def run():
    assert all(r['status']=='geometry_passed' for r in read(OUT/'OFFLINE_SUMMARY.json')['rows'])
    dest=OUT/'glm-probe-1';dest.mkdir(exist_ok=False)
    preserved=read(OUT/'PRESERVED_BEFORE.json')
    for p,d in preserved.items():assert sha(p)==d,p
    bindings={str(p):sha(p) for p in Path(__file__).parent.glob('*.py')}
    save(dest/'PROTOCOL.json',{'created_utc':now(),'pages':PAGES,'model':'glm-5.3-flash','new_physical_cap':CAP,
        'prior_v5_glm_physical':34,'prior_results_immutable':True,'shared_schema_geometry_corrections_per_batch':1,
        'spacing_candidates':[.75,.5,.25,0],'no_score_selection':True,'implementation_bindings':bindings,
        'source_sha256':sha(OLD/'SOURCES.json'),'output_limit':16384,'sdk_retries':0,'connection_attempts':3,'connection_backoff':[5,15],
        'scope':'four fixed development pages, existing accepted shallow plans; fresh local DSL, not a full new end-to-end experiment'})
    with (OUT/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        v5run.CURRENT_MODEL='glm-5.3-flash';live.LIVE=dest;live.request=producer.request;live.lower_local=producer.lower_local
        progress={'status':'running','pid':os.getpid(),'pages':{}}
        save(OUT/'ACTIVE_HANDOFF.json',dict(progress,phase='glm-probe-1',cap=CAP))
        client=Client(dest,'glm-5.3-flash',CAP);sources=read(OLD/'SOURCES.json')
        try:
            for page in PAGES:
                for old in (OLD/'glm-5.3-flash'/f'page-{page}').glob('shallow-*/ACCEPTED.json'):
                    new=dest/f'page-{page}'/old.parent.name/'ACCEPTED.json';new.parent.mkdir(parents=True,exist_ok=True);new.write_bytes(old.read_bytes())
                progress['current_page']=page;save(dest/'PROGRESS.json',progress)
                try:
                    row=live.synthesize(client,page,sources[page])
                    save(dest/f'page-{page}/MODEL_RESULT.json',row)
                    if row['status']=='geometry_failed':row=repair(page,Path(row['final_folder']),dest/f'page-{page}/spacing-repair',sources[page])
                except TerminalBatch as e:row={'page':page,'status':'generation_failed','error':str(e)}
                progress['pages'][page]=row;save(dest/f'page-{page}/RESULT.json',row);save(dest/'PROGRESS.json',progress)
                print('FINAL',page,row['status'],flush=True)
            for p,d in preserved.items():assert sha(p)==d,p
            progress['status']='completed'
        except Exception as e:
            progress.update(status='stopped',error=type(e).__name__+':'+str(e))
            save(dest/'LOCAL_STOP.json',{'error':progress['error'],'traceback':traceback.format_exc()});raise
        finally:
            client.close();progress['pid']=None;save(dest/'PROGRESS.json',progress)
            save(OUT/'ACTIVE_HANDOFF.json',dict(progress,phase='glm-probe-1',cap=CAP))
if __name__=='__main__':run()
