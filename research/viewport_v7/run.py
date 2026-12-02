import os,sys,json,math,fcntl,subprocess,traceback
from pathlib import Path
from copy import deepcopy
from PIL import Image
from viewport_v3.errors import ContractError,parse_json
from viewport_v3.contracts import check_shallow
from viewport_v3_live.wire import lower_shallow
from viewport_v3_live.client import TerminalBatch,StopRun
from viewport_v4.contracts import check_local
from viewport_v4.live import base
from viewport_v5 import run as v5run
from viewport_v5.client_json import Client as LegacyClient
from viewport_v5.alignment import compare
from viewport_v6.producer import request as bound_request,lower_local as strict_lower
from viewport_v6.pipeline import lower_local,emit_checked
from viewport_v6.offline import adjust,invariant,FACTORS
from viewport_v6.tracks import allocate_tracks,verify_only_widths
from .common import *

class Client(LegacyClient):
    def call(self,*args,**kwargs):
        if (N/'GLOBAL_STOP.json').exists():raise StopRun('PAIRED_RUN_STOPPED')
        try:return super().call(*args,**kwargs)
        except StopRun as e:
            if str(e)!='PHYSICAL_CAP':save(N/'GLOBAL_STOP.json',{'model':self.model,'reason':str(e),'time':now()})
            raise

def request(*args,**kwargs):
    body,bindings=bound_request(*args,**kwargs)
    for m in body['input']:
        for c in m['content']:
            if c['type']=='input_text':c['text']=c['text'].replace('GLM CONTRACT REMINDER:','CONTRACT REMINDER:')
    return body,bindings

def stage(client,folder,page,kind,index,entry,chunk,images,shallow=None,background=None):
    dest=folder/f'{kind}-{index:02d}';dest.mkdir(exist_ok=False)
    repair=None;observations=[]
    for attempt in (1,2):
        body,bindings=request(kind,entry,chunk,images,shallow,background,repair)
        text,raw=client.call(f'p{page}-{kind}{index}-v{attempt}',body,bindings)
        path=dest/f'v{attempt}.txt';path.write_text(text)
        value,errors=parse_json(text,kind);receipt=None;raw_valid=False
        try:
            if errors:raise ContractError(errors)
            if kind=='shallow':
                canonical=base.check(check_shallow(lower_shallow(value,chunk,background),chunk));raw_valid=True
            else:
                try:strict_lower(value,chunk,shallow);raw_valid=True
                except ContractError:pass
                canonical,receipt=lower_local(value,chunk,shallow)
                canonical=base.check(check_local(canonical,shallow,chunk))
            obs={'attempt':attempt,'raw_schema_valid':raw_valid,'pipeline_schema_valid':True,'repair_receipt':receipt}
            observations.append(obs);save(dest/f'v{attempt}.VALIDATION.json',obs)
            accepted={'canonical':canonical,'attempt':attempt,'observations':observations,'group_ids':[g['id'] for g in chunk],
                'wire_sha256':sha(path),'raw_first':attempt==1 and raw_valid,'pipeline_first':attempt==1,
                'automatic_structural_repair':bool(receipt and receipt['structural_repair'])}
            save(dest/'ACCEPTED.json',accepted)
            print(client.model,page,kind,index,'accepted',attempt,'raw',raw_valid,flush=True)
            return canonical,accepted
        except ContractError as exc:
            obs={'attempt':attempt,'raw_schema_valid':False,'pipeline_schema_valid':False,'issues':exc.issues}
            observations.append(obs);save(dest/f'v{attempt}.VALIDATION.json',obs)
            repair={'previous_output':value,'errors':exc.issues}
    raise TerminalBatch('STRUCTURAL_CORRECTION_EXHAUSTED:'+f'{kind}-{index}')

def emit(folder,sh,local,pre):
    # Only renderer ownership is serialized; provider requests remain per-model.
    with (N/'renderer.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        return emit_checked(folder,sh,local,pre)

def postprocess(folder,sh,local,entry,first,result):
    pre=entry['preflight'];current=deepcopy(local);final=first;steps=[]
    bad={e.get('group') for e in result['issues']}
    if bad:
        measurements=read(first/'render/GeneratedScreen.json')['diagnostics']['dslGeometry']
        trial=deepcopy(current);changes=[]
        for a,b in zip(current['locals'],trial['locals']):
            if a['group_id'] not in bad:continue
            root,delta=allocate_tracks(a['root'],measurements);verify_only_widths(a['root'],root,delta)
            b['root']=root;changes += [dict(x,group=a['group_id']) for x in delta]
        if changes:
            final=folder/'post-track';result=emit(final,sh,trial,pre);current=trial
            steps.append({'kind':'track_expansion','changes':changes,'issues_after':len(result['issues'])})
    baseline=deepcopy(current)
    for factor in FACTORS:
        bad={e.get('group') for e in result['issues']}
        if not bad:break
        trial=deepcopy(current)
        for a,b in zip(baseline['locals'],trial['locals']):
            if a['group_id'] in bad:b['root']=adjust(a['root'],factor)
            invariant(a['root'],b['root'])
        final=folder/('post-spacing-'+str(factor));result=emit(final,sh,trial,pre);current=trial
        steps.append({'kind':'spacing','factor':factor,'groups':sorted(bad),'issues_after':len(result['issues'])})
    save(folder/'POSTPROCESS.json',{'steps':steps,'api_requests':0,'selection':'fixed sequence, first strict geometry pass; never image or anchor scores'})
    return final,result,steps

def page(client,page,entry,dest):
    folder=dest/f'page-{page}';folder.mkdir(exist_ok=False)
    pre=entry['preflight'];groups=pre['groups'];overview=[('canonical application viewport',Path(entry['receipt']['reference']))]
    background=None;shrows=[];stages=[]
    for i,chunk in enumerate(base.batches(groups,12),1):
        value,meta=stage(client,folder,page,'shallow',i,entry,chunk,overview,background=background)
        shrows+=value['groups'];background=value['background'];stages.append(meta)
    sh=base.check(check_shallow({'schema':'uniui-shallow-v2','background':background,'groups':shrows},groups));save(folder/'shallow.json',sh)
    locals_=[]
    with Image.open(entry['receipt']['reference']) as im:
        for i,chunk in enumerate(base.batches(groups,3),1):
            images=list(overview)
            for g in chunk:
                crop=folder/'crops'/(g['id']+'.png');crop.parent.mkdir(exist_ok=True);b=g['box']
                im.crop([math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3])]).save(crop);images.append((g['id']+' canonical crop',crop))
            ids={g['id'] for g in chunk};sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
            value,meta=stage(client,folder,page,'local',i,entry,chunk,images,sub);locals_+=value['locals'];stages.append(meta)
    local=base.check(check_local({'locals':locals_},sh,groups));first=folder/'first-renderable'
    result=emit(first,sh,local,pre)
    initial={'raw_first_schema':all(s['raw_first'] for s in stages),'pipeline_first_schema':all(s['pipeline_first'] for s in stages),
        'schema_corrected_batches':sum(s['attempt']==2 for s in stages),'adapted_batches':sum(s['automatic_structural_repair'] for s in stages),
        'folder':str(first),'geometry_passed':result['geometry_check_passed'],'issues':result['issues'],
        'alignment':compare(entry,read(first/'render/GeneratedScreen.json'))}
    save(folder/'FIRST_RESULT.json',initial)
    final,g,steps=postprocess(folder,sh,local,entry,first,result)
    return {'page':page,'status':'geometry_passed' if g['geometry_check_passed'] else 'geometry_failed',
        'first':initial,'raw_first_geometry_success':initial['raw_first_schema'] and initial['geometry_passed'],
        'pipeline_first_geometry_success':initial['pipeline_first_schema'] and initial['geometry_passed'],
        'final_folder':str(final),'postprocess_steps':len(steps),'issues':g['issues'],
        'final_alignment':compare(entry,read(final/'render/GeneratedScreen.json')),'layout_review':'pending'}

def verify():
    for p,d in read(N/'IMPLEMENTATION_FREEZE.json').items():assert sha(p)==d,p
    for p,d in read(N/'PRESERVED_BEFORE.json').items():assert sha(p)==d,p

def run_model(model):
    assert model in MODELS;dest=N/model;v5run.CURRENT_MODEL=model
    with (dest/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);verify()
        p=read(dest/'PROGRESS.json');assert p['status']=='prepared'
        p.update(status='running',pid=os.getpid());save(dest/'PROGRESS.json',p)
        client=Client(dest,model,CAP)
        try:
            for ident in PAGES:
                p['current_page']=ident;save(dest/'PROGRESS.json',p)
                try:r=page(client,ident,read(SOURCE)[ident],dest)
                except TerminalBatch as e:r={'page':ident,'status':'generation_failed','error':str(e),'raw_first_geometry_success':False,'pipeline_first_geometry_success':False,'layout_review':'not_rendered'}
                except ContractError as e:r={'page':ident,'status':'generation_failed','error':'CROSS_BATCH_CANONICAL_VALIDATION','issues':e.issues,'raw_first_geometry_success':False,'pipeline_first_geometry_success':False,'layout_review':'not_rendered'}
                p['pages'][ident]=r;save(dest/f'page-{ident}/RESULT.json',r);save(dest/'PROGRESS.json',p)
                print('FINAL',model,ident,r['status'],flush=True)
            p['status']='completed';verify()
        except Exception as e:
            p.update(status='stopped',error=type(e).__name__+':'+str(e));save(dest/'LOCAL_STOP.json',{'error':p['error'],'traceback':traceback.format_exc()});raise
        finally:
            client.close();p['pid']=None;save(dest/'PROGRESS.json',p)

def both():
    with (N/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);verify()
        children=[];logs=[]
        for model in MODELS:
            log=(N/model/'process.log').open('x');logs.append(log)
            children.append(subprocess.Popen([sys.executable,'-m','viewport_v7.run',model],stdout=log,stderr=subprocess.STDOUT))
        save(N/'ACTIVE_HANDOFF.json',{'status':'running','pid':os.getpid(),'children':dict(zip(MODELS,[p.pid for p in children])),'caps':dict.fromkeys(MODELS,CAP)})
        codes=[p.wait() for p in children]
        for f in logs:f.close()
        save(N/'ACTIVE_HANDOFF.json',{'status':'completed_pending_visual_review' if codes==[0,0] else 'stopped_pending_review','pid':None,'exit_codes':dict(zip(MODELS,codes))})
        print('PAIRED_FINISHED',codes,flush=True)
if __name__=='__main__':both() if sys.argv[1]=='both' else run_model(sys.argv[1])
