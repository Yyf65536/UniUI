"""Bounded development probe, separate from the unstarted fixed20 study."""
import fcntl,json,math,os,traceback,subprocess
from pathlib import Path
from PIL import Image
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v3.errors import parse_json,ContractError
from viewport_v3.contracts import check_shallow
from viewport_v3_live.wire import lower_shallow
from viewport_v3_live.client import Client as OfficialClient,TerminalBatch,load_key,BASE
from viewport_v4.contracts import check_local
from viewport_v4.live import base
from viewport_v6.pipeline import emit_checked
from viewport_v7 import run as feedback
from .producer import request
from .flat_wire import lower
from .pre_render import check as source_check
from .source_layout import repair as orientation
from .replay import OUT

N=OUT/'openai-development-1'
MODEL='gpt-5.6-terra'
PAGES=['2','177']
CAP=24

class Client(OfficialClient):
    def __init__(self,root,cap=CAP):
        import httpx2
        from openai import OpenAI
        self.root=Path(root);self.cap=cap;self.key=load_key()
        assert system_proxy()==read(N/'PROTOCOL.json')['system_proxy'],'PROXY_CHANGED_AFTER_FREEZE'
        self.api=OpenAI(api_key=self.key,base_url=BASE,max_retries=0,
            http_client=httpx2.Client(proxy=system_proxy(),trust_env=False,follow_redirects=False,
                verify=True,timeout=httpx2.Timeout(300,connect=30)))
    def call(self,stage,body,images):
        # Match the uniform typed-map transport's syntax-only mode. Strict
        # canonical validation is local and never bypassed.
        schema=body['text']['format']['schema']
        body['input'][0]['content'].append({'type':'input_text','text':'Return exactly one JSON object matching this schema; no prose or Markdown. JSON SCHEMA:\n'+json.dumps(schema,ensure_ascii=False)})
        body['text']['format']={'type':'json_object'}
        return super().call(stage,body,images)

def system_proxy():
    fields={}
    for line in subprocess.check_output(['scutil','--proxy'],text=True).splitlines():
        if ':' in line:
            key,value=line.split(':',1);fields[key.strip()]=value.strip()
    assert fields.get('HTTPSEnable')=='1','SYSTEM_HTTPS_PROXY_DISABLED'
    assert fields.get('HTTPSProxy')=='127.0.0.1' and fields.get('HTTPSPort')=='7890','UNBOUND_SYSTEM_PROXY'
    return 'http://127.0.0.1:7890'

def verify():
    for path,digest in read(N/'FREEZE.json').items():assert sha(path)==digest,path

def prepare():
    N.mkdir(exist_ok=False)
    sources=read(OUT/'SOURCES.draft.json');save(N/'SOURCES.json',{p:sources[p] for p in PAGES})
    paths=list((ROOT/'research').glob('viewport_v*/*.py'))+[N/'SOURCES.json',ROOT/'src/uniui/llm.py',ROOT/'scripts/local_pilot.py']
    save(N/'FREEZE.json',{str(p):sha(p) for p in paths})
    stages=sum((len(sources[p]['preflight']['groups'])+11)//12+(len(sources[p]['preflight']['groups'])+2)//3 for p in PAGES)
    save(N/'PROTOCOL.json',{'created':now(),'scope':'bounded repair diagnostic; NOT formal20 controls/ablations',
        'pages':PAGES,'model':MODEL,'physical_cap':CAP,'planned_initial_stages':stages,'max_output_tokens':16384,
        'sdk_retries':0,'structural_correction_per_batch':1,'transport_attempts_per_exact_request_including_history':3,
        'backoff_seconds':[5,15],'length_retry':False,'paid_geometry_retry':False,'score_selection':False,
        'other_provider_error':'stop and preserve; refusal/permission/balance never bypassed',
        'mode':'uniform typed flat parent maps; JSON syntax mode with local exact schema/canonical validation',
        'mode_reference':'https://developers.openai.com/api/docs/guides/structured-outputs',
        'first_raw_and_post_layout_recorded_separately':True,'frozen':sha(N/'FREEZE.json'),
        'source_readiness':'20 source hashes and strict topology pass; remaining layout defects are the object of this probe',
        'old_results_read_only':True,'system_proxy':system_proxy(),
        'transport_change':'new binding to currently configured local proxy; historical configuration preserved',
        'credentials':'existing official.env, only official HTTPS API origin; verified TLS via existing system CONNECT proxy'})
    save(N/'PROGRESS.json',{'status':'prepared','pages':{},'pid':None})

def stage(client,folder,page,kind,index,entry,chunk,images,shallow=None,background=None):
    dest=folder/f'{kind}-{index:02d}';dest.mkdir();correction=None
    for attempt in (1,2):
        body,bindings=request(MODEL,kind,entry,chunk,images,shallow,background,correction)
        text,raw=client.call(f'p{page}-{kind}{index}-v{attempt}',body,bindings)
        (dest/f'v{attempt}.txt').write_text(text)
        value,errors=parse_json(text,kind);raw_valid=False
        try:
            if errors:raise ContractError(errors)
            if kind=='shallow':canonical=base.check(check_shallow(lower_shallow(value,chunk,background),chunk))
            else:
                canonical,binding=lower(value,chunk,shallow)
                canonical=base.check(check_local(canonical,shallow,chunk));raw_valid=True
                base.check(source_check(canonical,entry))
            raw_valid=True
            accepted={'canonical':canonical,'attempt':attempt,'raw_first':attempt==1,'group_ids':[g['id'] for g in chunk]}
            save(dest/'ACCEPTED.json',accepted)
            print(page,kind,index,'accepted',attempt,flush=True);return canonical,accepted
        except ContractError as exc:
            save(dest/f'v{attempt}.REJECTED.json',{'raw_canonical_valid':raw_valid,'issues':exc.issues})
            correction={'previous_output':value,'errors':exc.issues}
    raise TerminalBatch(f'STRUCTURAL_CORRECTION_EXHAUSTED:{kind}-{index}')

def page(client,ident,entry):
    folder=N/f'page-{ident}';folder.mkdir();pre=entry['preflight'];groups=pre['groups']
    overview=[('canonical application viewport',Path(entry['receipt']['reference']))]
    background=None;shrows=[];stages=[]
    for i,chunk in enumerate(base.batches(groups,12),1):
        value,meta=stage(client,folder,ident,'shallow',i,entry,chunk,overview,background=background)
        shrows+=value['groups'];background=value['background'];stages.append(meta)
    sh=base.check(check_shallow({'schema':'uniui-shallow-v2','background':background,'groups':shrows},groups))
    save(folder/'shallow.json',sh);locals_=[]
    with Image.open(entry['receipt']['reference']) as image:
        for i,chunk in enumerate(base.batches(groups,3),1):
            images=list(overview)
            for g in chunk:
                p=folder/'crops'/(g['id']+'.png');p.parent.mkdir(exist_ok=True);b=g['box']
                image.crop([math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3])]).save(p)
                images.append((g['id']+' canonical crop',p))
            ids={g['id'] for g in chunk};sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
            value,meta=stage(client,folder,ident,'local',i,entry,chunk,images,sub);locals_+=value['locals'];stages.append(meta)
    local=base.check(check_local({'locals':locals_},sh,groups))
    first=folder/'first-renderable';initial=emit_checked(first,sh,local,pre)
    sh2,local2,proof=orientation(sh,local,entry);save(folder/'ORIENTATION.json',proof)
    base.check(check_local(local2,sh2,groups))
    orient=first;result=initial
    if proof['changes']:
        orient=folder/'source-orientation';result=emit_checked(orient,sh2,local2,pre)
    feedback.N=N
    final,result,steps=feedback.postprocess(folder,sh2,local2,entry,orient,result)
    return {'page':ident,'status':'geometry_passed' if result['geometry_check_passed'] else 'geometry_failed',
        'raw_first_schema':all(s['raw_first'] for s in stages),'first_geometry':initial,'first_folder':str(first),
        'final_folder':str(final),'final_geometry':result,'orientation_changes':len(proof['changes']),
        'schema_corrections':sum(s['attempt']==2 for s in stages),'layout_review':'pending','postprocess':steps}

def run():
    with (N/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);verify()
        p=read(N/'PROGRESS.json');assert p['status']=='prepared'
        p.update(status='running',pid=os.getpid());save(N/'PROGRESS.json',p)
        client=None
        try:
            client=Client(N,cap=CAP)
            for ident in PAGES:
                p['current_page']=ident;save(N/'PROGRESS.json',p)
                try:row=page(client,ident,read(N/'SOURCES.json')[ident])
                except TerminalBatch as exc:row={'page':ident,'status':'generation_failed','error':str(exc),'scores':None}
                p['pages'][ident]=row;save(N/f'page-{ident}/RESULT.json',row);save(N/'PROGRESS.json',p)
            verify();p['status']='completed_pending_review'
        except Exception as exc:
            p.update(status='stopped',error=type(exc).__name__+':'+str(exc))
            save(N/'LOCAL_STOP.json',{'error':p['error'],'traceback':traceback.format_exc()});raise
        finally:
            if client:client.close()
            p['pid']=None;save(N/'PROGRESS.json',p)

if __name__=='__main__':
    import sys
    {'prepare':prepare,'run':run}[sys.argv[1]]()
