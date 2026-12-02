"""Complete only the unrun final batch after lossless saved-output tree repair.

No new generation for rejected/restored groups. All v6 requests still share
the32 physical cap. Original probe failure is retained unchanged.
"""
import fcntl,os,math,traceback
from pathlib import Path
from PIL import Image
from viewport_v4 import live
from viewport_v5 import run as v5run
from viewport_v5.client_json import Client
from viewport_v3_live.client import TerminalBatch
from .offline import OLD,OUT,read,save,sha,now,repair
from . import producer

def run():
    prior=OUT/'glm-probe-1';p=read(prior/'PROGRESS.json')
    assert p['status']=='completed' and p['pid'] is None
    assert p['pages']['159']['error']=='STRUCTURAL_CORRECTION_EXHAUSTED:p159-local3-v2'
    assert not (prior/'STOP.json').exists()
    dest=OUT/'detached-completion-1';dest.mkdir(exist_ok=False)
    ledger=(prior/'requests.jsonl').read_bytes();(dest/'requests.jsonl').write_bytes(ledger)
    for path,digest in read(OUT/'PRESERVED_BEFORE.json').items():assert sha(path)==digest,path
    save(dest/'PROTOCOL.json',{'created_utc':now(),'page':'159','new_generation':'only previously unrun local batch4 (g10)',
        'no_regeneration_groups':['g01','g02','g03','g04','g05','g06','g07','g08','g09'],
        'repair':'unambiguous parent-ID keyed detached children; all81 node payloads preserved; strict canonical validation',
        'ledger_prefix_bytes':len(ledger),'ledger_prefix_sha256':sha(prior/'requests.jsonl'),'total_v6_physical_cap':32,
        'schema_corrections_for_new_batch':1,'new_geometry_model_corrections':0,
        'implementation_bindings':{str(f):sha(f) for f in Path(__file__).parent.glob('*.py')},
        'saved_batch_binding':sha(OUT/'detached-offline-1/ACCEPTED.json')})
    with (OUT/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        status={'status':'running','pid':os.getpid(),'phase':'detached-completion-1'};save(OUT/'ACTIVE_HANDOFF.json',status)
        client=Client(dest,'glm-5.3-flash',32)
        try:
            v5run.CURRENT_MODEL='glm-5.3-flash';live.LIVE=dest;live.request=producer.request;live.lower_local=producer.lower_local
            page='159';folder=dest/'page-159';folder.mkdir();entry=read(OLD/'SOURCES.json')[page];pre=entry['preflight']
            sh=read(prior/'page-159/shallow.json');local={'locals':[]}
            for i in [1,2]:local['locals']+=read(prior/f'page-159/local-{i:02d}/ACCEPTED.json')['canonical']['locals']
            local['locals']+=read(OUT/'detached-offline-1/ACCEPTED.json')['canonical']['locals']
            chunk=pre['groups'][9:];assert [g['id'] for g in chunk]==['g10']
            images=[('canonical application viewport',Path(entry['receipt']['reference']))]
            with Image.open(entry['receipt']['reference']) as im:
                for g in chunk:
                    b=g['box'];crop=folder/(g['id']+'.png');im.crop([math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3])]).save(crop);images.append((g['id']+' canonical crop',crop))
            sub=dict(sh,groups=[g for g in sh['groups'] if g['id']=='g10'])
            try:
                value=live.call(client,page,'local',4,entry,chunk,images,sub);local['locals']+=value['locals']
                initial=folder/'initial';initial.mkdir();result=live.emit_render(initial,sh,local,pre)
                row={'page':page,'status':'geometry_passed' if result['geometry_check_passed'] else 'geometry_failed','final_folder':str(initial),'issues':result['issues']}
                if result['issues']:row=repair(page,initial,folder/'spacing-repair',entry)
            except TerminalBatch as e:row={'page':page,'status':'generation_failed','error':str(e)}
            save(dest/'RESULT.json',row);status.update(status='completed',result=row)
            assert (dest/'requests.jsonl').read_bytes().startswith(ledger)
            print('RECOVERED159',row['status'],flush=True)
        except Exception as e:
            status.update(status='stopped',error=str(e));save(dest/'LOCAL_STOP.json',{'error':str(e),'traceback':traceback.format_exc()});raise
        finally:
            client.close();status['pid']=None;save(dest/'PROGRESS.json',status);save(OUT/'ACTIVE_HANDOFF.json',status)
if __name__=='__main__':run()
