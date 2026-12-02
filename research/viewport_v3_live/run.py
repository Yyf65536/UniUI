"""Versioned fixed-cohort OpenAI stability probe; never writes historical runs."""
import argparse
import base64
import fcntl
import json
import math
import os
import subprocess
import traceback
from pathlib import Path
from datetime import datetime, timezone
from PIL import Image
from viewport_v3.contracts import check_shallow, check_local
from viewport_v3.errors import parse_json, ContractError
from viewport_v3.pipeline import compile_validated, evidence_binding, compose
from .wire import shallow_schema, local_schema, lower_shallow, lower_local
from .client import Client, StopRun, TerminalBatch, save, sha

ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'outputs/uniform-viewport20-3model-20261103'
P0=ROOT/'outputs/viewport-v3-p0-offline-20261104'
OUT=ROOT/'outputs/viewport-v3-openai-stability-20261104/phase-1'
PAGES=['169','373','21','182']
NODE='$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node'

def read(p):return json.loads(Path(p).read_text())
def now():return datetime.now(timezone.utc).isoformat()
def batches(groups,n):return [groups[i:i+n] for i in range(0,len(groups),n)]
def check(result):
    if not result['valid']:raise ContractError(result['issues'])
    return result['value']

def snapshot():
    result={str(p):sha(p) for base in (OLD,P0) for p in base.rglob('*') if p.is_file()}
    old=read(OLD/'PROTOCOL.json')
    for field in ['implementation_bindings','metric_weight_bindings','protected_historical_bindings']:
        for p,digest in old[field].items():
            if sha(p)!=digest:raise RuntimeError('HISTORICAL_BINDING_CHANGED:'+p)
            result[p]=digest
    for p,digest in read(P0/'ACCEPTANCE.json')['implementation_bindings'].items():
        if sha(p)!=digest:raise RuntimeError('P0_BINDING_CHANGED:'+p)
        result[p]=digest
    return result

def init():
    if OUT.exists():raise RuntimeError('OUTPUT_ALREADY_EXISTS')
    protected=snapshot();mapping={v['page']:v['receipt'] for v in read(OLD/'INPUT_MAPPING.json').values()}
    pre={r['page']:r for r in read(P0/'run-3/PREFLIGHT.json')}
    sources={p:{'receipt':mapping[p],'preflight':pre[p]} for p in PAGES}
    for page,value in sources.items():
        if not value['preflight']['valid']:raise RuntimeError('INVALID_PREFLIGHT:'+page)
        for field in ['source','native_content','reference']:
            r=value['receipt']
            if sha(r[field])!=r[field+'_sha256']:raise RuntimeError('SOURCE_CHANGED')
            protected[r[field]]=r[field+'_sha256']
    OUT.mkdir(parents=True)
    save(OUT/'SOURCES.json',sources);save(OUT/'PRESERVED_BEFORE.json',protected)
    impl={str(p):sha(p) for p in Path(__file__).parent.glob('*.py')}
    impl[str(ROOT/'tests/test_viewport_v3_live.py')]=sha(ROOT/'tests/test_viewport_v3_live.py')
    impl[str(ROOT/'renderers/expo-render.js')]=sha(ROOT/'renderers/expo-render.js')
    save(OUT/'PROTOCOL.json',dict(created_utc=now(),pages=PAGES,model='gpt-5.6-terra',reasoning='low',
         purpose='development stability probe; not replacement benchmark or causal DSL comparison',
         max_physical_requests=48,sdk_retries=0,max_output_tokens=16384,
         shallow_batch_group_cap=12,local_batch_group_cap=3,structure_corrections_per_batch=1,
         connection_attempts_including_history=3,connection_backoff_seconds=[5,15],
         incomplete_policy='terminal batch; no length retry',other_provider_error_policy='stop and preserve',
         canonical_constraints='unchanged viewport_v2 DSL; viewport_v3 validators and compiler final gates',
         wire_changes=['server strict JSON schema','exact group keys','sparse style pairs','host-owned root kind/id/role','group namespaced component and child IDs'],
         multibatch_authorized=True,upstream='frozen borrowed GUIGroup; core/context adapter P0',
         authorization='User clarified official OpenAI API testing now; GLM/DeepSeek only after OpenAI stability established.',
         implementation_bindings=impl,sources_sha256=sha(OUT/'SOURCES.json'),
         preserved_manifest_sha256=sha(OUT/'PRESERVED_BEFORE.json')))
    save(OUT/'PROGRESS.json',{'status':'prepared','pages':{},'pid':None})

def verify():
    protocol=read(OUT/'PROTOCOL.json')
    if protocol['pages']!=PAGES:raise RuntimeError('COHORT_CHANGED')
    if sha(OUT/'SOURCES.json')!=protocol['sources_sha256']:raise RuntimeError('SOURCES_CHANGED')
    if sha(OUT/'PRESERVED_BEFORE.json')!=protocol['preserved_manifest_sha256']:raise RuntimeError('MANIFEST_CHANGED')
    for p,digest in {**read(OUT/'PRESERVED_BEFORE.json'),**protocol['implementation_bindings']}.items():
        if sha(p)!=digest:raise RuntimeError('BOUND_FILE_CHANGED:'+p)

def body(stage,groups,canvas,images,shallow=None,background=None,repair=None):
    schema=shallow_schema(groups,background) if stage=='shallow' else local_schema(groups)
    prompt='''Reconstruct the visible application UI from the attached source evidence as hierarchical DSL. No TSX or image embedding. Exclude OS status/navigation glyphs; include application controls. Geometry and viewport are authoritative. The first image is the whole application viewport. Remaining images are labelled group context crops; each group owns its region. All dimensions, typography and spacing in the DSL use CANONICAL canvas pixels, not native screenshot pixels. Preserve the visible semantic content and hierarchy; use nested flex row/column layouts. No per-leaf absolute positioning. The output must match the supplied strict schema.
Styles use a sparse array of {key,value} pairs, no duplicate keys. Use only the supported keys. Do not invent paddingVertical, borderTopWidth, position, height percentages or icon names. Every text/input MUST explicitly supply fontSize, lineHeight and color; lineHeight >= fontSize. All containers must have at least one real child; no empty spacer containers. Use margins/padding/gap for whitespace. Width percentages must be >0 and <=100. Entire page has at most250 nodes and depth10. Child IDs must be unique within their group and must not be 'root'. Optional node fields are null when absent. Avoid overlarge text/spacing; contents should fit the supplied group region.
SHALLOW: provide semantic component suffix, role and root layout for each requested group, plus a consistent page background. The host supplies exact group IDs/schema tag and namespaces component names.
LOCAL: only provide style and children of each requested group root. The host supplies root kind and role from the validated shallow plan, and namespaces child IDs. Do not emit another envelope/root node. A button owns nonempty children and explicit row/column layout. Unsupported artwork remains a representation limitation; do not invent textual substitutes or discard supported visible labels to pass validation.'''
    content=[{'type':'input_text','text':prompt+'\n'+json.dumps({'stage':stage,'canvas':canvas,'groups':groups,'shallow':shallow,'fixed_background':background},ensure_ascii=False)}]
    if repair:
        content.append({'type':'input_text','text':'One structural correction for this batch only. Preserve valid content. Fix ALL listed errors; other accepted batches are immutable.\n'+json.dumps(repair,ensure_ascii=False)})
    bindings=[]
    for label,p in images:
        data=p.read_bytes();bindings.append({'label':label,'path':str(p),'sha256':sha(p)})
        content.extend([{'type':'input_text','text':label},{'type':'input_image','detail':'high','image_url':'data:image/png;base64,'+base64.b64encode(data).decode()}])
    return {'model':'gpt-5.6-terra','input':[{'role':'user','content':content}],
            'reasoning':{'effort':'low'},'max_output_tokens':16384,'store':False,
            'text':{'format':{'type':'json_schema','name':'uniui_'+stage,'strict':True,'schema':schema}}},bindings

def call_batch(client,page,stage,index,groups,canvas,images,shallow=None,background=None):
    folder=OUT/f'page-{page}'/f'{stage}-{index:02d}';folder.mkdir(parents=True,exist_ok=True)
    if (folder/'ACCEPTED.json').exists():return read(folder/'ACCEPTED.json')['canonical']
    repair=None
    for attempt in range(2):
        tag=f'p{page}-{stage}{index}-v{attempt+1}'
        request,bindings=body(stage,groups,canvas,images,shallow,background,repair)
        # Completed requests can be recovered locally after interruption; never resend them.
        prior=[e for e in client.events() if e['stage']==tag and e['event']=='completed']
        if prior:
            raw=read(prior[-1]['response_file'])
            if raw['status']!='completed':raise TerminalBatch('PREVIOUS_INCOMPLETE_RESPONSE')
            text=''.join(c['text'] for item in raw['output'] for c in item.get('content',[]) if c.get('type')=='output_text')
        else:text,raw=client.call(tag,request,bindings)
        textfile=folder/f'v{attempt+1}.txt'
        if not textfile.exists():textfile.write_text(text)
        value,errors=parse_json(text,stage)
        try:
            if errors:raise ContractError(errors)
            trace=[]
            if stage=='shallow':canonical=check(check_shallow(lower_shallow(value,groups,background),groups,normalize=False))
            else:
                canonical,trace=lower_local(value,groups,shallow)
                canonical=check(check_local(canonical,shallow,groups))
            save(folder/'ACCEPTED.json',{'canonical':canonical,'trace':trace,'attempt':attempt+1,'wire_sha256':sha(textfile),'group_ids':[g['id'] for g in groups]})
            print(tag,'accepted',flush=True);return canonical
        except ContractError as exc:
            save(folder/f'v{attempt+1}.rejected.json',{'issues':exc.issues,'response_status':raw['status']})
            print(tag,'rejected',len(exc.issues),'issues',flush=True)
            repair={'previous_output':value if value is not None else text,'errors':exc.issues}
    raise TerminalBatch('STRUCTURAL_CORRECTION_EXHAUSTED:'+tag)

def synthesize(client,page,entry):
    folder=OUT/f'page-{page}';folder.mkdir(exist_ok=True)
    pre=entry['preflight'];r=entry['receipt'];groups=pre['groups'];canvas=pre['canvas']
    overview=[('canonical application overview',Path(r['reference']))]
    all_shallow=[];background=None
    for i,chunk in enumerate(batches(groups,12),1):
        result=call_batch(client,page,'shallow',i,chunk,canvas,overview,background=background)
        background=result['background'];all_shallow.extend(result['groups'])
    shallow=check(check_shallow({'schema':'uniui-shallow-v2','background':background,'groups':all_shallow},groups,normalize=False))
    save(folder/'shallow.json',shallow)
    locals_=[]
    with Image.open(r['native_content']) as native:
        for i,chunk in enumerate(batches(groups,3),1):
            images=list(overview)
            for g in chunk:
                b=g['native_box'];box=[max(0,math.floor(b[0])),max(0,math.floor(b[1])),min(native.width,math.ceil(b[2])),min(native.height,math.ceil(b[3]))]
                crop=folder/'crops'/f'{g["id"]}.png';crop.parent.mkdir(exist_ok=True)
                if not crop.exists():native.crop(box).save(crop)
                images.append((g['id']+' native context crop; canonical box '+str(g['box'])+'; core '+str(g['core_box']),crop))
            ids={g['id'] for g in chunk};subset=dict(shallow,groups=[g for g in shallow['groups'] if g['id'] in ids])
            result=call_batch(client,page,'local',i,chunk,canvas,images,shallow=subset)
            locals_.extend(result['locals'])
    local=check(check_local({'locals':locals_},shallow,groups));save(folder/'local.json',local)
    code,proof,norm=compile_validated(shallow,local,groups,canvas,response_binding=evidence_binding(groups,canvas))
    unified,_=compose(shallow,local,groups,canvas);save(folder/'unified-dsl.json',unified)
    (folder/'GeneratedScreen.tsx').write_text(code);save(folder/'COMPILE_PROOF.json',proof)
    return {'status':'compiled','page':page,'node_count':proof['node_count'],'code_sha256':sha(folder/'GeneratedScreen.tsx')}

def render(page,entry):
    folder=OUT/f'page-{page}';source=folder/'GeneratedScreen.tsx'
    if (folder/'RENDER.json').exists():return read(folder/'RENDER.json')
    if (folder/'render').exists():raise RuntimeError('PRESERVE_PARTIAL_RENDER_REQUIRES_VERSIONED_RECOVERY')
    env=dict(os.environ);env['PATH']=str(Path(NODE).parent)+os.pathsep+env.get('PATH','')
    w,h=entry['receipt']['canvas']
    command=[NODE,str(ROOT/'renderers/expo-render.js'),str(source),'--expo-dir',str(ROOT/'renderers/expo-runner'),
        '--output-dir',str(folder/'render'),'--width',str(w),'--height',str(h),'--port','8093','--timeout','120000']
    with (folder/'render.log').open('x') as log:
        result=subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=210)
    receipt={'exit_code':result.returncode,'command':command,'typecheck_required':True}
    save(folder/'RENDER.json',receipt);print(page,'render',result.returncode,flush=True)
    return receipt

def run():
    with (OUT/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (OUT/'STOP.json').exists():raise StopRun('PROVIDER_STOP_MUST_NOT_BE_BYPASSED')
        verify();sources=read(OUT/'SOURCES.json');progress=read(OUT/'PROGRESS.json')
        progress.update(status='running',pid=os.getpid(),updated_utc=now());save(OUT/'PROGRESS.json',progress)
        client=Client(OUT)
        try:
            for page in PAGES:
                if page in progress['pages']:continue
                progress.update(current_page=page,updated_utc=now());save(OUT/'PROGRESS.json',progress)
                try:
                    result=synthesize(client,page,sources[page]);receipt=render(page,sources[page])
                    result.update(status='rendered' if receipt['exit_code']==0 else 'render_failed',render=receipt)
                except TerminalBatch as exc:result={'page':page,'status':'generation_failed','error':str(exc)}
                progress['pages'][page]=result;save(OUT/f'page-{page}'/'RESULT.json',result)
                save(OUT/'PROGRESS.json',progress)
            verify();progress['status']='completed'
            save(OUT/'PRESERVATION.json',{'all_bound_files_unchanged':True,'checked_utc':now(),'count':len(read(OUT/'PRESERVED_BEFORE.json'))})
        except Exception as exc:
            progress.update(status='stopped',error=type(exc).__name__+':'+str(exc))
            save(OUT/'LOCAL_STOP.json',{'error':progress['error'],'traceback':traceback.format_exc()})
            raise
        finally:
            client.close();progress.update(pid=None,updated_utc=now());save(OUT/'PROGRESS.json',progress)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['init','run','verify']);args=parser.parse_args()
    {'init':init,'run':run,'verify':verify}[args.action]()
