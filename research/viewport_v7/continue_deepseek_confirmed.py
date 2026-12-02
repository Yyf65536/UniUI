"""Bounded DeepSeek continuation after explicit user version confirmation.
Original stop and all historical model outputs remain immutable.
"""
import os,fcntl,shutil,json,hashlib,traceback
from pathlib import Path
from .common import ROOT,N as ORIGINAL,SOURCE,PAGES,read,save,sha,now,CAP
from . import run
from viewport_v5 import run as v5run
from viewport_v3.errors import ContractError
from viewport_v3_live.client import TerminalBatch,StopRun
from .deepseek_client_confirmed import Client as ConfirmedClient

R=ROOT/'outputs/viewport-v7-deepseek-continuation-1-20261105'
MODEL='deepseek-v4.1-flash'
BASE_STAGE=run.stage

class Client(ConfirmedClient):
    def call(self,stage,body,images):
        completed=[e for e in self.events() if e['event']=='completed' and e['stage']==stage]
        if not completed:
            if (R/'GLOBAL_STOP.json').exists():raise StopRun('PAIRED_RUN_STOPPED')
            try:return super().call(stage,body,images)
            except StopRun as e:
                if str(e)!='PHYSICAL_CAP':save(R/'GLOBAL_STOP.json',{'model':MODEL,'reason':str(e),'time':now()})
                raise
        assert len(completed)==1
        messages=[];schema=body['text']['format']['schema']
        for m in body['input']:
            content=[{'text':b['text']} if b['type']=='input_text' else {'image':b['image_url']} for b in m['content']]
            content.append({'text':'Return exactly one JSON object conforming to this schema. No Markdown fences, prose or TSX. JSON SCHEMA:\n'+json.dumps(schema,ensure_ascii=False)})
            messages.append({'role':m['role'],'content':content})
        digest=hashlib.sha256(json.dumps(messages,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        e=completed[0];assert digest==e['body_sha256'],'REPLAY_BODY_CHANGED'
        raw=read(Path(e['response_file']));assert raw['model'] in read(Path(__file__).with_name('DEEPSEEK_MODEL_PREFERENCE.json'))['accepted_reported_names']
        return ''.join(c['text'] for o in raw['output'] for c in o.get('content',[]) if c['type']=='output_text'),raw

def cached_stage(client,folder,page,kind,index,*args,**kwargs):
    cached=R/MODEL/'resume-cache'/f'page-{page}'/f'{kind}-{index:02d}'
    if (cached/'ACCEPTED.json').exists():
        dest=folder/f'{kind}-{index:02d}';shutil.copytree(cached,dest)
        a=read(dest/'ACCEPTED.json');return a['canonical'],a
    return BASE_STAGE(client,folder,page,kind,index,*args,**kwargs)

def init():
    stopped=read(ORIGINAL/'GLOBAL_STOP.json')
    assert stopped['model']=='deepseek-v4.1-flash' and stopped['reason']=='RESPONSE_MODEL_STOP'
    assert read(ORIGINAL/MODEL/'STOP.json')['actual']=='deepseek-flash'
    progress=read(ORIGINAL/MODEL/'PROGRESS.json');assert progress['status']=='stopped' and progress['pid'] is None
    es=[json.loads(x) for x in (ORIGINAL/MODEL/'requests.jsonl').read_text().splitlines()]
    assert len([e for e in es if e['event']=='started'])==len([e for e in es if e['event']=='completed'])==10
    assert all(e.get('response_model') in read(Path(__file__).with_name('DEEPSEEK_MODEL_PREFERENCE.json'))['accepted_reported_names'] for e in es if e['event']=='completed')
    R.mkdir(exist_ok=False);shutil.copytree(ORIGINAL/MODEL,R/MODEL)
    (R/MODEL/'STOP.json').rename(R/MODEL/'STOP.before-user-confirmation.json')
    for name in ['PROTOCOL.json','LANDMARKS.json','LANDMARKS.v2.json','EVALUATION_ADDENDUM.json']:(R/name).write_bytes((ORIGINAL/name).read_bytes())
    bindings=read(ORIGINAL/'IMPLEMENTATION_FREEZE.json');bindings[str(Path(__file__))]=sha(Path(__file__));save(R/'IMPLEMENTATION_FREEZE.json',bindings)
    preserve=read(ORIGINAL/'PRESERVED_BEFORE.json')
    for f in (ORIGINAL/MODEL).rglob('*'):
        if f.is_file():preserve[str(f)]=sha(f)
    for f in [ORIGINAL/'GLOBAL_STOP.json',ORIGINAL/'deepseek-v4.1-flash/STOP.json']:preserve[str(f)]=sha(f)
    save(R/'PRESERVED_BEFORE.json',preserve)
    for p in (R/MODEL).glob('page-*'):
        if p.name[5:] not in progress['pages']:
            cache=R/MODEL/'resume-cache';cache.mkdir(exist_ok=True);p.rename(cache/p.name)
    save(R/'RECOVERY.json',{'created_utc':now(),'reason':'User confirmed v4.1-flash; accept only the exact recorded aliases and continue pending stages',
        'same_method_and_prompts':True,'same_six_page_cohort':PAGES,'physical_cap_including_prior':48,'prior_physical':10,
        'ledger_prefix_sha256':sha(ORIGINAL/MODEL/'requests.jsonl'),'ledger_prefix_bytes':(ORIGINAL/MODEL/'requests.jsonl').stat().st_size,
        'prior_completed_pages':list(progress['pages']),'user_confirmation':read(Path(__file__).with_name('DEEPSEEK_MODEL_PREFERENCE.json')),'no_glm_calls':True,'original_stop_preserved':True})
    for f in [Path(__file__).with_name('deepseek_client_confirmed.py'),Path(__file__).with_name('DEEPSEEK_MODEL_PREFERENCE.json'),R/'RECOVERY.json',R/'PROTOCOL.json']:
        bindings[str(f)]=sha(f)
    for f in (R/MODEL/'resume-cache').rglob('*'):
        if f.is_file():bindings[str(f)]=sha(f)
    save(R/'IMPLEMENTATION_FREEZE.json',bindings)
    glm=ROOT/'outputs/viewport-v7-glm-continuation-1-20261105'
    for f in glm.rglob('*'):
        if f.is_file():preserve[str(f)]=sha(f)
    save(R/'PRESERVED_BEFORE.json',preserve)
    progress.update(status='prepared',pid=None);progress.pop('error',None);save(R/MODEL/'PROGRESS.json',progress)
    save(R/'ACTIVE_HANDOFF.json',{'status':'prepared','pid':None,'model':MODEL})

def work():
    run.N=R;run.stage=cached_stage;v5run.CURRENT_MODEL=MODEL;dest=R/MODEL
    with (R/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);run.verify()
        p=read(dest/'PROGRESS.json');assert p['status']=='prepared'
        p.update(status='running',pid=os.getpid());save(dest/'PROGRESS.json',p);save(R/'ACTIVE_HANDOFF.json',{'status':'running','pid':os.getpid(),'model':MODEL})
        client=Client(dest,MODEL,CAP)
        try:
            for ident in PAGES:
                if ident in p['pages']:continue
                p['current_page']=ident;save(dest/'PROGRESS.json',p)
                try:row=run.page(client,ident,read(SOURCE)[ident],dest)
                except TerminalBatch as e:row={'page':ident,'status':'generation_failed','error':str(e),'raw_first_geometry_success':False,'pipeline_first_geometry_success':False,'layout_review':'not_rendered'}
                except ContractError as e:row={'page':ident,'status':'generation_failed','error':'CROSS_BATCH_CANONICAL_VALIDATION','issues':e.issues,'raw_first_geometry_success':False,'pipeline_first_geometry_success':False,'layout_review':'not_rendered'}
                p['pages'][ident]=row;save(dest/f'page-{ident}/RESULT.json',row);save(dest/'PROGRESS.json',p);print('FINAL',MODEL,ident,row['status'],flush=True)
            run.verify();p['status']='completed'
        except Exception as e:
            p.update(status='stopped',error=str(e));save(dest/'CONTINUATION_STOP.json',{'error':str(e),'traceback':traceback.format_exc()});raise
        finally:
            client.close();p['pid']=None;save(dest/'PROGRESS.json',p);save(R/'ACTIVE_HANDOFF.json',{'status':p['status'],'pid':None,'model':MODEL})
if __name__=='__main__':
    import sys
    init() if sys.argv[1]=='init' else work()
