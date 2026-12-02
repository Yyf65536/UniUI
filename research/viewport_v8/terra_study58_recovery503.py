"""User-authorized one-shot retry of the exact503 body; old58 remains read-only."""
import fcntl
import hashlib
import json
import os
import shutil
import traceback
from pathlib import Path
from viewport_v4.common import read,save,sha,now
from viewport_v3_live.client import StopRun,TerminalBatch
from . import terra_study58_v2 as original
from .producer_v14 import request

OLDN=original.N
N=original.OUT/'terra-fixed20-within-model58-http503-recovery1'
TARGET='p169-local3-v1'
ORIGINAL_STAGE=original.stage


def verify():
    active=original.N
    try:
        original.N=OLDN;original.verify()
    finally:original.N=active
    assert sha(N/'PROTOCOL.json')==read(N/'PROTOCOL_BINDING.json')['sha256']
    assert all(sha(p)==h for p,h in read(N/'RECOVERY_FREEZE.json').items())
    for arm in original.CAPS:
        old=(OLDN/arm/'requests.jsonl').read_bytes()
        assert (N/arm/'requests.jsonl').read_bytes().startswith(old)


def stage(client,folder,page,kind,index,*args,**kwargs):
    dest=folder/f'{kind}-{index:02d}'
    if (dest/'ACCEPTED.json').exists():
        meta=read(dest/'ACCEPTED.json')
        return meta['canonical'],meta
    # The failed503 left an empty stage directory. Only the recovery copy is
    # removed; no response, diagnostic or source artifact may be discarded.
    if dest.exists():
        assert dest.is_dir() and not list(dest.iterdir())
        dest.rmdir()
    return ORIGINAL_STAGE(client,folder,page,kind,index,*args,**kwargs)


class Client(original.Client):
    def event(self,value):
        super().event(value)
        if getattr(self,'single_recovery',False) and value['event']=='failed':
            save(self.root/'STOP.json',dict(stage=TARGET,reason='one_authorized_recovery_attempt_failed',
                                          exception=value.get('exception'),http_status=value.get('http_status')))
            raise StopRun('ONE_SHOT_503_RECOVERY_FAILED')

    def call(self,name,body,images):
        self.single_recovery=name==TARGET
        if self.single_recovery:
            plan=read(OLDN/'PROPOSED_503_RECOVERY.json')
            actual=hashlib.sha256(json.dumps(original.transport_body(body),ensure_ascii=False,sort_keys=True).encode()).hexdigest()
            assert actual==plan['original_body_sha256'],'RECOVERY_BODY_MUST_BE_BYTE_EQUIVALENT'
            prior=[e for e in self.events() if e['stage']==TARGET]
            assert len(prior)==2 and prior[0]['event']=='started' and prior[1]['event']=='failed' and prior[1]['http_status']==503
        try:return super().call(name,body,images)
        finally:self.single_recovery=False


def prepare():
    assert not N.exists()
    assert read(OLDN/'PROGRESS.json')['pid'] is None
    with (OLDN/'process.lock').open() as lock:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    original.verify()
    plan=read(OLDN/'PROPOSED_503_RECOVERY.json');assert all(sha(p)==h for p,h in plan['binding'].items())
    old_bindings={str(p):sha(p) for p in OLDN.rglob('*') if p.is_file()}
    shutil.copytree(OLDN,N,symlinks=True)
    for p in [N/'STOP.json',N/'full/STOP.json']:
        assert p.exists();p.rename(p.with_name('ORIGINAL_503_STOP.json'))
    state=read(OLDN/'PROGRESS.json');state.update(status='prepared_recovery',pid=None)
    state.pop('error',None);save(N/'PROGRESS.json',state)
    entry=read(N/'SOURCES.json')['169'];chunk=list(original.base.batches(entry['preflight']['groups'],3))[2]
    shallow=read(N/'full/page-169/shallow.json');ids={g['id'] for g in chunk}
    sub=dict(shallow,groups=[g for g in shallow['groups'] if g['id'] in ids])
    images=[('canonical application viewport',Path(entry['receipt']['reference']))]+[(g['id']+' canonical crop',N/'full/page-169/crops'/(g['id']+'.png')) for g in chunk]
    body,bindings=request(original.MODEL,'local',entry,chunk,images,sub,source_advances=read(original.CACHE/'169.json'))
    actual=hashlib.sha256(json.dumps(original.transport_body(body),ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    assert actual==plan['original_body_sha256']
    save(N/'RECOVERY.json',dict(created=now(),user_authorization='允许一次503恢复重试并继续',
        original_root=str(OLDN),exact_target=TARGET,original_body_sha256=actual,dry_body_match=True,
        additional503_recovery_attempts=1,combined_cap_including_old=135,arm_caps_including_old=original.CAPS,
        on_recovery_request_failure='stop immediately including connection error; no second recovery request',
        remaining_tasks='after success continue original frozen schedule; original other stop rules unchanged',
        completed_pages_reused=['159/full','159/direct_rn'],accepted169_stages_reused=['shallow-01','local-01','local-02']))
    protocol=read(OLDN/'PROTOCOL.json');protocol['recovery503']=str(N/'RECOVERY.json')
    save(N/'PROTOCOL.json',protocol);save(N/'PROTOCOL_BINDING.json',{'sha256':sha(N/'PROTOCOL.json')})
    files=[Path(__file__),N/'RECOVERY.json']
    files+=list(N.glob('*/page-*/crops/*.png'))+list(N.glob('direct_rn/page-*/REQUEST_TEMPLATE.json'))+list(N.glob('direct_rn/page-*/IMAGE_BINDINGS.json'))
    save(N/'RECOVERY_FREEZE.json',{**old_bindings,**{str(p):sha(p) for p in files}})
    verify();print('recovery prepared;exact body hash matched;old10physical retained;no call sent',flush=True)


def run():
    with (N/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);verify()
        state=read(N/'PROGRESS.json');assert state['status']=='prepared_recovery'
        original.N=N;original.stage=stage
        sources=read(N/'SOURCES.json');clients={};capped=set();done={(r['page'],r['arm']) for r in state['results']}
        state.update(status='generating_recovery',pid=os.getpid());save(N/'PROGRESS.json',state)
        try:
            for task in read(N/'SCHEDULE.json'):
                page,arm=task['page'],task['arm']
                if (page,arm) in done:continue
                state['current_task']=task;save(N/'PROGRESS.json',state)
                if arm in capped:result=dict(status='not_run',error='ARM_PHYSICAL_CAP',folder=None)
                else:
                    if arm not in clients:clients[arm]=Client(arm)
                    try:result=original.full(clients[arm],page,sources[page]) if arm=='full' else original.direct(clients[arm],page)
                    except (TerminalBatch,StopRun) as exc:
                        if isinstance(exc,StopRun) and str(exc)!='PHYSICAL_CAP':raise
                        if str(exc)=='PHYSICAL_CAP':capped.add(arm)
                        result=dict(status='generation_failed',error=str(exc),folder=None,all_stages_first=False)
                save(N/arm/('page-'+page)/'GENERATION_RESULT.json',result)
                state['results'].append(dict(task,**result));state['completed_tasks']+=1;save(N/'PROGRESS.json',state)
                print(page,arm,result['status'],flush=True)
            verify();state['status']='generation_complete_pending_review_render_metrics'
        except Exception as exc:
            state.update(status='stopped',error=type(exc).__name__+':'+str(exc))
            save(N/'STOP.json',dict(created=now(),error=state['error'],current_task=state['current_task'],traceback=traceback.format_exc()));raise
        finally:
            for client in clients.values():client.close()
            state['pid']=None;save(N/'PROGRESS.json',state)


if __name__=='__main__':
    import sys
    {'prepare':prepare,'run':run}[sys.argv[1]]()
