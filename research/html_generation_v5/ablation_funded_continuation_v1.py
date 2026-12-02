"""Versioned, failure-preserving recovery after externally verified funding."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,fcntl,json,os,shutil
from viewport_v4.common import ROOT,read,save,sha
from .ablation_paths_v1 import factorial_root
from .ablation_audit_v1 import audit
from .ablation_controls_v2 import NODE
from .length_client_funding_v1 import Client
from . import ablation_factorial_v2 as factor
from . import ablation_budget_v1 as budget

MODELS=['glm-5.3-flash','deepseek-v4.1-flash']
HEALTH=ROOT/'outputs/html20-ablation-funding-check-v1-20261110/RESULT.json'

def locations(name):
    if name=='budget':return budget.OUT,ROOT/'outputs/html20-ablation-budget-funding-v1-20261110'
    if name=='repeat3':
        base=ROOT/'outputs/html20-ablation-repeats-v1-20261110/repeat-3'
        return base/'factorial',base/'factorial-funding-v1'
    return factorial_root(int(name[1]),int(name[3])),ROOT/f'outputs/html20-ablation-{name}-funding-v1-20261110'

def archive(root,file):
    if file.exists():
        dest=root/'pre-funding-interrupted-results'/file.relative_to(root)
        dest.parent.mkdir(parents=True,exist_ok=True);file.rename(dest)

def prepare(name):
    old,out=locations(name);assert read(HEALTH)['status']=='provider_available';assert not out.exists()
    with (old/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);audit(old,closed=True)
        shutil.copytree(old,out);protocol=read(old/'PROTOCOL.json');shutil.copy2(old/'PROTOCOL.json',out/'PRE_FUNDING_PROTOCOL.json')
        protocol['funding_recovery']=dict(original_root=str(old),original_protocol_sha256=sha(old/'PROTOCOL.json'),health_check=str(HEALTH),health_check_sha256=sha(HEALTH),
            user_authorization='充值后继续全部实验',verified_external_state_change=True,service_epoch=1,
            accounting='Retain every pre-funding physical attempt, diagnostic, token and unknown charge. Denied calls resume unchanged in linked child ledgers with at most3 transient attempts per tier in this one verified epoch. No automatic further epochs.',
            selection='Never resample completed valid outputs or terminal structural failures; only provider-interrupted and unstarted work resumes.')
        for f in [old/'PROTOCOL.json',HEALTH,HEALTH.parent/'PROTOCOL.json',Path(__file__).resolve()]+[Path(__file__).with_name(n) for n in ['length_client_funding_v1.py','length_client_v2.py','length_policy_v2.py']]:protocol['input_bindings'][str(f)]=sha(f)
        save(out/'PROTOCOL.json',protocol)
        stop_files=[]
        for f in list(out.rglob('STOP.json')):
            r=read(f);assert r.get('http_status')==403 and 'insufficient_balance' in r.get('message',''),str(f)
            stop_files.append(str(f.relative_to(out)));f.rename(f.with_name('PRE_FUNDING_STOP.json'))
        # Archive only results, never request ledgers (which stay in their paths).
        resumed=[]
        if name=='budget':
            for model in MODELS:
                for f in list((out/model).glob('*/page-*/RESULT.json')):
                    r=read(f)
                    if str(r.get('reason','')).startswith('StopRun:'):
                        resumed.append(str(f.relative_to(out)));archive(out,f)
        else:
            for model in MODELS:
                invalid_initial=set();final_renders=set()
                for f in list((out/model/'groups').glob('*/*/*/FIRST.json')):
                    if str(read(f).get('reason','')).startswith('StopRun:'):
                        page,arm,gid=f.parent.parts[-3:];invalid_initial.add((page,arm));resumed.append(str(f.relative_to(out)))
                        f.rename(f.with_name('PRE_FUNDING_FIRST.json'))
                for f in list((out/model/'groups').glob('*/*/*/FINAL.json')):
                    r=read(f);page,arm,gid=f.parent.parts[-3:]
                    if (page,arm) in invalid_initial or any(str(r.get(k,'')).startswith('StopRun:') for k in ['reason','correction_error']):
                        final_renders.add((page,arm));resumed.append(str(f.relative_to(out)));f.rename(f.with_name('PRE_FUNDING_FINAL.json'))
                for page,arm in invalid_initial:archive(out,out/model/('raw' if arm=='dsl' else 'direct_initial')/f'page-{page}')
                for page,arm in final_renders:
                    archive(out,out/model/('generated' if arm=='dsl' else 'direct_groups')/f'page-{page}')
                    if arm=='dsl':archive(out,out/model/'full'/f'page-{page}')
        for name_ in ['PROVIDER_STATUS.json','EXTENSION_LAUNCH.json','RECOVERY_LAUNCH.json','LUNA_COMPLETION.json','CLOSED_AUDIT.json']:
            if (out/name_).exists():(out/name_).rename(out/('PRE_FUNDING_'+name_))
        save(out/'FUNDING_PREPARED.json',dict(created_utc=datetime.now(timezone.utc).isoformat(),protocol_sha256=sha(out/'PROTOCOL.json'),old_root=str(old),stop_files=stop_files,resumed_records=resumed,models_to_run=MODELS,old_successes_and_structural_failures_retained=True))
        audit(out,closed=True);print('FUNDED_PREPARED',name,len(resumed),flush=True)

def run(name):
    old,out=locations(name);assert (out/'FUNDING_PREPARED.json').exists();p=read(out/'PROTOCOL.json')
    file=out/'FUNDING_LAUNCH.json';record=read(file) if file.exists() else dict(status='running',completed_chunks=[])
    record.update(pid=os.getpid(),updated_utc=datetime.now(timezone.utc).isoformat());save(file,record)
    factor.Client=Client;budget.Client=Client
    if name=='budget':
        # The original budget runner owns its root lock and model semaphores.
        budget.OUT=out;budget.MODELS=list(MODELS);budget.run(p['pages'],'budget')
        record['status']='run_returned';record['updated_utc']=datetime.now(timezone.utc).isoformat();save(file,record);audit(out,closed=True);return
    with (out/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for i in range(0,len(p['pages']),4):
            chunk=p['pages'][i:i+4]
            if chunk in record['completed_chunks']:continue
            factor.run(out,NODE,chunk,MODELS)
            stopped=read(out/'PROVIDER_STATUS.json')['stopped_models'];record['completed_chunks'].append(chunk)
            record.update(updated_utc=datetime.now(timezone.utc).isoformat(),stopped_models=stopped)
            if stopped:record['status']='provider_stopped';save(file,record);return
            save(file,record)
        audit(out,closed=True);record.update(status='all_planned_pages_closed',updated_utc=datetime.now(timezone.utc).isoformat());save(file,record)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('operation',choices=['prepare','run']);a.add_argument('name',choices=['g1c1','g1c0','g0c1','g0c0','budget','repeat3']);v=a.parse_args();prepare(v.name) if v.operation=='prepare' else run(v.name)
