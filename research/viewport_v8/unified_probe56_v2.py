"""Bounded two-page, two-backend test of the already offline-verified shared producer.
Original20 study is immutable; no score retries or deterministic layout repair.
"""
from pathlib import Path
import fcntl,json,math,os
from PIL import Image
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v3_live.client import StopRun,TerminalBatch
from viewport_v3.contracts import check_shallow
from viewport_v4.contracts import check_local
from viewport_v4.live import base
from viewport_v4.compiler import compose
from viewport_v4.gates import gate
from viewport_v6.compiler import compile_rn
from .probe_stage_v7 import stage
from .producer_v14 import request
from .transport_v2 import Client
from .evaluate_artifact_isolated_v4 import evaluate
from .source_advance_evidence_v3 import validated_chunk
OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
N=OUT/'glm-deepseek-unified-probe56-local-recovery1'
CACHE=OUT/'offline-source-brackets50-local-recovery1'
MODELS=['glm-5.3-flash','deepseek-v4.1-flash']
PAGES=['159','354']
CAP=20

def verify():
    protocol=read(N/'PROTOCOL.json')
    assert sha(N/'PROTOCOL.json')==read(N/'PROTOCOL_BINDING.json')['sha256']
    assert sha(N/'FREEZE.json')==protocol['freeze_sha256']
    for path in [N/'FREEZE.json',OLD/'FREEZE.json',CACHE/'FREEZE.json',ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        b=read(path);b=b.get('bindings',b)
        assert all(sha(p)==h for p,h in b.items())

def prepare():
    assert not N.exists()
    for p in [OLD/'process.lock',OUT/'openai-source-brackets-probe51/process.lock',OUT/'paper-feedback-v6-within-model54/process.lock']:
        with p.open() as lock:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    for p in [OLD/'FREEZE.json',CACHE/'FREEZE.json']:
        assert all(sha(p)==h for p,h in read(p).items())
    N.mkdir();sources={p:read(OLD/'SOURCES.json')[p] for p in PAGES}
    save(N/'SOURCES.json',sources);save(N/'SOURCE_GOLD.json',{'pages':{p:read(OLD/'SOURCE_GOLD.json')['pages'][p] for p in PAGES}})
    files=list((ROOT/'research').glob('viewport_v*/*.py'))+list((ROOT/'research/viewport_v8').glob('*.cjs'))
    files += [N/'SOURCES.json',N/'SOURCE_GOLD.json',OLD/'PROTOCOL.json',OLD/'FREEZE.json',CACHE/'FREEZE.json',CACHE/'AUDIT_REPORT.json',OUT/'paper-delivery55/REQUIREMENT_EVIDENCE.json',OUT/'PAPER_PRIORITY_DECISION.v54.json',ROOT/'src/uniui/llm.py',ROOT/'scripts/local_pilot.py']
    dry=[]
    for model in MODELS:
        (N/model).mkdir()
        for page,entry in sources.items():
            folder=N/model/('page-'+page);(folder/'crops').mkdir(parents=True)
            evidence=read(CACHE/(page+'.json'));validated_chunk(entry,entry['preflight']['groups'],evidence)
            files += [CACHE/(page+'.json'),Path(entry['review']['ocr_path'])]+[Path(entry['receipt'][k]) for k in ('source','native_content','reference')]
            with Image.open(entry['receipt']['reference']) as im:
                for group in entry['preflight']['groups']:
                    b=group['box'];p=folder/'crops'/(group['id']+'.png')
                    im.crop([math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3])]).save(p);files.append(p)
            # Construct actual prospective local requests against saved shallow inputs, never send.
            shallow=read(OLD/model/'full'/('page-'+page)/'shallow.json');files.append(OLD/model/'full'/('page-'+page)/'shallow.json')
            for i,chunk in enumerate(base.batches(entry['preflight']['groups'],3),1):
                ids={g['id'] for g in chunk};sub=dict(shallow,groups=[g for g in shallow['groups'] if g['id'] in ids])
                images=[('canonical application viewport',Path(entry['receipt']['reference']))]+[(g['id']+' canonical crop',folder/'crops'/(g['id']+'.png')) for g in chunk]
                body,bindings=request(model,'local',entry,chunk,images,sub,source_advances=evidence)
                texts=[b['text'] for b in body['input'][0]['content'] if b['type']=='input_text']
                assert sum(t.startswith('WIRE_CONTRACT_GUIDE=') for t in texts)==1
                assert sum('SOURCE_INITIAL_WIDTH_BRACKETS=' in t for t in texts)==1
                assert body['max_output_tokens']==16384 and body['model']==model
                assert all(sha(b['path'])==b['sha256'] for b in bindings)
                dry.append({'model':model,'page':page,'local_batch':i,'schema_guide':True,'source_width_brackets':True,'request_sent':False})
    iso=OUT/'offline-divider-axis-19';project=Path(read(iso/'ISOLATION.json')['isolated_project'])
    for b in [read(iso/'DEPENDENCY_PARITY.json')['files'],read(iso/'ISOLATION.json')['project_hashes']]:
        assert all(sha(project/p)==h for p,h in b.items())
    files += [iso/'ISOLATION.json',iso/'DEPENDENCY_PARITY.json']
    save(N/'DRY_REQUEST_CHECKS.json',dry);files.append(N/'DRY_REQUEST_CHECKS.json')
    save(N/'FREEZE.json',{str(p):sha(p) for p in files})
    save(N/'PROTOCOL.json',{'created':now(),'models':MODELS,'pages':PAGES,'planned_pages':4,'initial_stages_per_model':9,'physical_cap_per_model':CAP,'combined_physical_cap':40,'sdk_retries':0,'max_output_tokens':16384,'structural_corrections_per_stage':1,'connection_attempts_including_history':3,'backoff_seconds':[5,15],'length_retry':False,'score_reroll':False,'automatic_expansion':False,'producer':'producer_v14','stage':'probe_stage_v7','validator':'owned_root_diagnostics_v2','schema_and_acceptance_unchanged':True,'scope':'targeted development probe; not replacement20 or held-out/causal test','selection':'159 historical GLM initial schema errors and354 terminal duplicate-key/enum/range violations; selected by contract diagnosis, not image scores','user_authorization':'User authorized continued uniform-pipeline GLM/DeepSeek bounded testing; paper-first instruction replaces all-page exact-position promotion prerequisite, not metric or schema thresholds.','endpoint':'https://gateway.example.invalid/v1/chat/completions','credential':'independent existing legacy credential only; official.env never sent to legacy endpoint','response_aliases':read(OLD/'PROTOCOL.json')['reported_model_aliases'],'transport':'transport_v2 unchanged','render':'initial accepted DSL only, trusted compiler; no deterministic feedback; shared isolated renderer','metrics':'all14 for every available output, irrespective of geometry gates; no render=null','errors':'permission/balance/policy/unknown provider errors stop all; no bypass; exact length is terminal page failure; local error stops with originals retained','success_reporting':'first/final availability and per-page14quality/geometry separately; no score-based repeat or automatic further trial','freeze_sha256':sha(N/'FREEZE.json')})
    save(N/'PROTOCOL_BINDING.json',{'sha256':sha(N/'PROTOCOL.json')})
    save(N/'PROGRESS.json',{'status':'prepared','pid':None,'rows':[{'model':m,'page':p,'status':'not_run','first_generation_evaluable':False,'render_folder':None,'metrics':None} for m in MODELS for p in PAGES]})
    verify();print({'prepared':str(N),'planned_initial':18,'combined_cap':40,'dry_request_checks':len(dry)},flush=True)

def generate(client,page,entry,model):
    folder=N/model/('page-'+page);groups=entry['preflight']['groups']
    overview=[('canonical application viewport',Path(entry['receipt']['reference']))]
    shrows=[];background=None;stages=[]
    for index,chunk in enumerate(base.batches(groups,12),1):
        value,meta=stage(client,folder,page,'shallow',index,entry,chunk,overview,background=background,model=model,source_advances=read(CACHE/(page+'.json')))
        shrows+=value['groups'];background=value['background'];stages.append(meta)
    sh=base.check(check_shallow({'schema':'uniui-shallow-v2','background':background,'groups':shrows},groups))
    save(folder/'shallow.json',sh);locals_=[]
    for index,chunk in enumerate(base.batches(groups,3),1):
        ids={g['id'] for g in chunk};sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
        images=overview+[(g['id']+' canonical crop',folder/'crops'/(g['id']+'.png')) for g in chunk]
        value,meta=stage(client,folder,page,'local',index,entry,chunk,images,sub,model=model,source_advances=read(CACHE/(page+'.json')))
        locals_+=value['locals'];stages.append(meta)
    local=base.check(check_local({'locals':locals_},sh,groups));save(folder/'local.json',local)
    unified=compose(sh,local,entry['preflight']);code,proof=compile_rn(unified)
    save(folder/'unified-dsl.json',unified);save(folder/'COMPILE_PROOF.json',proof)
    artifact=folder/'GeneratedScreen.tsx';artifact.write_text(code)
    review=folder/'EXECUTION_REVIEW.json';save(review,{'source_sha256':sha(artifact),'execution_review_passed':True,
        'basis':'Exact trusted compiler output of strictly validated canonical DSL; no model-produced executable source.'})
    measured=evaluate(artifact,folder/'evaluation',entry,read(N/'SOURCE_GOLD.json')['pages'][page],review,
        expo_dir=OUT/'offline-divider-axis-19/isolated-expo',port=8199)
    available=measured['status']!='render_failed'
    if available:
        (folder/'render').symlink_to(folder/'evaluation/render',target_is_directory=True)
        save(folder/'STRONG_GATE.json',gate(unified,read(folder/'render/GeneratedScreen.json')))
    return {'page':page,'status':'evaluable' if available else 'render_failed',
        'first_generation_evaluable':available and all(s['attempt']==1 for s in stages),
        'accepted_stages':len(stages),'structural_corrections':sum(s['attempt']==2 for s in stages),
        'measurement':measured,'render_folder':str(folder) if available else None,'visual_acceptance':None}


def run():
    with (N/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);verify()
        progress=read(N/'PROGRESS.json');assert progress['status']=='prepared'
        progress.update(status='running',pid=os.getpid());save(N/'PROGRESS.json',progress)
        client=None
        try:
            for model in MODELS:
                client=Client(N/model,model,CAP)
                for page in PAGES:
                    progress['current']={'model':model,'page':page};save(N/'PROGRESS.json',progress)
                    try:result=generate(client,page,read(N/'SOURCES.json')[page],model)
                    except TerminalBatch as exc:result={'page':page,'status':'generation_failed','first_generation_evaluable':False,'error':str(exc),'render_folder':None,'metrics':None}
                    result['model']=model
                    position=next(i for i,r in enumerate(progress['rows']) if (r['model'],r['page'])==(model,page))
                    progress['rows'][position]=result;save(N/model/('page-'+page)/'RESULT.json',result);save(N/'PROGRESS.json',progress)
                client.close();client=None
            verify();progress['status']='generation_complete_metrics_pending'
        except Exception as exc:
            progress.update(status='stopped',error=type(exc).__name__+':'+str(exc))
            save(N/'LOCAL_STOP.json',{'error':progress['error'],'current':progress.get('current')});raise
        finally:
            if client:client.close()
            progress['pid']=None;save(N/'PROGRESS.json',progress)
            save(N/'METRIC_INPUTS.json',{'sources':str(N/'SOURCES.json'),'rows':[{'model':r['model'],'page':r['page'],'arm':'initial_accepted_DSL','render_folder':r['render_folder'],'generation_status':r['status']} for r in progress['rows']]})

if __name__=='__main__':
    import sys
    {'prepare':prepare,'run':run}[sys.argv[1]]()
