"""User-authorized two-page initial source-width bracket guidance development probe.

Separate frozen directory; no old experiment changes or automatic expansion.
Initial accepted DSL is evaluated without layout retries or deterministic repairs.
"""
from copy import deepcopy
from pathlib import Path
import fcntl
import json
import math
import os
from PIL import Image
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v3_live.client import Client as Official, StopRun, TerminalBatch, load_key, BASE
from viewport_v3.contracts import check_shallow
from viewport_v4.contracts import check_local
from viewport_v4.live import base
from viewport_v4.compiler import compose
from viewport_v4.gates import gate
from viewport_v6.compiler import compile_rn
from .probe_stage_v7 import stage
from .probe import system_proxy
from .evaluate_artifact_isolated_v4 import evaluate
from .source_advance_evidence_v3 import validated_chunk

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
N=OUT/'openai-source-brackets-probe51'
CACHE=OUT/'offline-source-brackets50-local-recovery1'
OFFLINE=CACHE
MODEL='gpt-5.6-terra'
PAGES=['373','21']
CAP=20


def transport_body(body):
    assert body['model']==MODEL and body['max_output_tokens']==16384
    assert body['reasoning']=={'effort':'low'} and body['store'] is False
    result=deepcopy(body);schema=result['text']['format']['schema']
    result['input'][0]['content'].append({'type':'input_text','text':
        'Return exactly one JSON object matching this schema; no prose or Markdown. JSON SCHEMA:\n'+json.dumps(schema,ensure_ascii=False)})
    result['text']['format']={'type':'json_object'}
    return result


class Client(Official):
    def __init__(self):
        import httpx2
        from openai import OpenAI
        self.root=N;self.cap=CAP;self.key=load_key()
        proxy=system_proxy();assert proxy==read(N/'PROTOCOL.json')['system_proxy']
        self.api=OpenAI(api_key=self.key,base_url=BASE,max_retries=0,
            http_client=httpx2.Client(proxy=proxy,trust_env=False,follow_redirects=False,
                verify=True,timeout=httpx2.Timeout(300,connect=30)))

    def call(self,name,body,images):
        try:return super().call(name,transport_body(body),images)
        except TerminalBatch as exc:
            # Only an observed output-limit terminal is a page-level failure.
            # Refusals, other incompleteness and unknown provider errors stop.
            completed=[e for e in self.events() if e['stage']==name and e['event']=='completed']
            raw=read(completed[-1]['response_file']) if completed else {}
            reason=(raw.get('incomplete_details') or {}).get('reason')
            if raw.get('status')=='incomplete' and reason=='max_output_tokens':
                save(N/('LENGTH_TERMINAL-'+name+'.json'),{'stage':name,'response_file':completed[-1]['response_file'],
                    'reason':reason,'usage':raw.get('usage'),'no_retry':True})
                raise TerminalBatch('LENGTH_TERMINAL_NO_RETRY') from None
            save(N/'STOP.json',{'stage':name,'reason':'unexpected_response_terminal',
                'incomplete_reason':reason,'original_error':str(exc)})
            raise StopRun('UNEXPECTED_RESPONSE_TERMINAL') from None


def verify():
    binding=read(N/'PROTOCOL_BINDING.json')
    assert sha(N/'PROTOCOL.json')==binding['sha256']
    assert sha(N/'FREEZE.json')==read(N/'PROTOCOL.json')['freeze_sha256']
    for file in (OLD/'FREEZE.json',N/'FREEZE.json',OUT/'openai-unified-probe37/FREEZE.json',
                 OUT/'openai-source-advance-probe44/FREEZE.json',CACHE/'FREEZE.json',
                 ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json'):
        bindings=read(file);bindings=bindings.get('bindings',bindings)
        assert all(sha(p)==h for p,h in bindings.items())


def prepare():
    assert not N.exists()
    assert read(OLD/'PROGRESS.json')['pid'] is None
    for lock_path in (OLD/'process.lock',OLD/'offline-metric-worker/process.lock',OUT/'openai-unified-probe37/process.lock',
                      OUT/'openai-source-advance-probe44/process.lock'):
        with lock_path.open('r') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert all(sha(p)==h for p,h in read(OLD/'FREEZE.json').items())
    assert len(read(OFFLINE/'AUDIT_REPORT.json')['actual_request_transport_checks'])==60
    assert all(r['schema_images_model_budget_unchanged'] and r['shallow_request_exactly_unchanged'] and not r['request_sent'] for r in read(OFFLINE/'AUDIT_REPORT.json')['actual_request_transport_checks'])
    assert read(OFFLINE/'AUDIT_REPORT.json')['source_rows']==740
    assert len(read(OFFLINE/'CORRECTION_TRANSPORT_AUDIT.json')['rows'])==9
    assert all(sha(p)==h for p,h in read(CACHE/'FREEZE.json').items())
    for historical in ['openai-unified-probe37','openai-source-advance-probe44']:
        assert read(OUT/historical/'PROGRESS.json')['pid'] is None
        assert all(sha(p)==h for p,h in read(OUT/historical/'FREEZE.json').items())
    assert read(OUT/'openai-unified-probe37/PROGRESS.json')['pid'] is None
    assert read(OFFLINE/'STAGE_REPLAY_AUDIT.json')['exact_saved_canonical_stages']==9
    for page in PAGES:
        entry=read(OLD/'SOURCES.json')[page]
        validated_chunk(entry,entry['preflight']['groups'],read(CACHE/(page+'.json')))
    load_key()  # Validate ownership and official endpoint, never print or copy.
    proxy=system_proxy();N.mkdir()
    sources={p:read(OLD/'SOURCES.json')[p] for p in PAGES};save(N/'SOURCES.json',sources)
    save(N/'SOURCE_GOLD.json',{'pages':{p:read(OLD/'SOURCE_GOLD.json')['pages'][p] for p in PAGES}})
    paths=list((ROOT/'research').glob('viewport_v*/*.py'))
    paths+=list((ROOT/'research/viewport_v8').glob('*.cjs'))+list((ROOT/'renderers').glob('*diagnostics*.js'))
    paths+=[N/'SOURCES.json',N/'SOURCE_GOLD.json',OLD/'PROTOCOL.json',OLD/'FREEZE.json']
    paths += [ROOT/'src/uniui/fullpage_metrics.py',ROOT/'src/uniui/element_metrics.py',
              ROOT/'research/run_blind_eval_twenty.py',ROOT/'.local/evaluation-vision-ocr-v1',
              ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json']
    weights=read(ROOT/'outputs/uniform-viewport20-3model-20261103/PROTOCOL.json')['metric_weight_bindings']
    assert all(sha(p)==h for p,h in weights.items())
    paths += [Path(p) for p in weights]
    paths += [OFFLINE/'AUDIT_REPORT.json',OFFLINE/'PROTOCOL.json',OFFLINE/'STAGE_REPLAY_AUDIT.json',CACHE/'PROTOCOL.json',CACHE/'AUDIT_REPORT.json']
    paths += [CACHE/(p+'.json') for p in PAGES]
    paths += [CACHE/'FREEZE.json',CACHE/'CORRECTION_TRANSPORT_AUDIT.json',CACHE/'COMPLETION_RECEIPT.json',
              OUT/'NEXT_BOUNDED_VALIDATION_PLAN.v51.json',OUT/'openai-source-advance-probe44/FREEZE.json',
              OUT/'openai-source-advance-probe44/AUDIT_REPORT.json']
    paths += [OUT/'openai-unified-probe37/FREEZE.json',OUT/'openai-unified-probe37/AUDIT_REPORT.json']
    for page,entry in sources.items():
        paths += [Path(entry['receipt'][k]) for k in ('source','native_content','reference')]
        paths.append(Path(entry['review']['ocr_path']))
        folder=N/('page-'+page);(folder/'crops').mkdir(parents=True)
        with Image.open(entry['receipt']['reference']) as image:
            for group in entry['preflight']['groups']:
                b=group['box'];p=folder/'crops'/(group['id']+'.png')
                image.crop([math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3])]).save(p);paths.append(p)
    iso=OUT/'offline-divider-axis-19';isolation=read(iso/'ISOLATION.json');project=Path(isolation['isolated_project'])
    dep=read(iso/'DEPENDENCY_PARITY.json')
    assert dep['all_bytes_equal'] and all(sha(project/p)==h for p,h in dep['files'].items())
    assert all(sha(project/p)==h for p,h in isolation['project_hashes'].items())
    paths += [iso/'ISOLATION.json',iso/'DEPENDENCY_PARITY.json']
    save(N/'FREEZE.json',{str(p):sha(p) for p in paths})
    count=sum(math.ceil(len(e['preflight']['groups'])/12)+math.ceil(len(e['preflight']['groups'])/3) for e in sources.values())
    save(N/'PROTOCOL.json',{'created':now(),'pages':PAGES,'model':MODEL,'reasoning_effort':'low',
        'scope':'two targeted development pages; generation-readiness probe, not a new formal20 or held-out test',
        'authorization':'User allowed limited additional official OpenAI testing for373/21 stability, then GLM/DeepSeek only after readiness.',
        'planned_initial_stages':count,'physical_cap':CAP,'sdk_retries':0,'max_output_tokens':16384,
        'structural_corrections_per_stage':1,'connection_attempts_including_history':3,'backoff_seconds':[5,15],
        'length_retry':False,'paid_geometry_retry':False,'score_selection':False,'automatic_expansion':False,
        'schema':'unchanged strict local schema/canonical gates; JSON syntax transport as earlier probes',
        'producer':'producer_v14','stage':'probe_stage_v7','credential':'local official.env only; never persisted',
        'endpoint':BASE+'/responses','system_proxy':proxy,'tls_verification':True,'redirects':False,
        'other_errors':'stop; permission/balance/policy refusal stops without bypass',
        'render':'unchanged compiler; initial accepted DSL, no deterministic feedback or font/content repair',
        'metrics':'all14 on every available render; layout failure does not suppress metrics; no-render null',
        'readiness':'source50 all20 caches/740source rows/25160measurements/2960old-width parity;60actual local request checks,9saved stage replays,9correction bodies and9unit tests; live effect unknown',
        'source_reference_cache':str(CACHE),'source_reference_fonts':'system fixed6–32px grid17sizes times weights400/600; measured bracketing pairs and explicit out-of-range, not source font labels',
        'promotion_gate':'2/2 first and final evaluable, 2/2 unchanged whole-page geometry and source-anchor pass; no source content loss. Otherwise no automatic GLM/DeepSeek expansion.',
        'comparison':'same two targeted pages as probes37/44, newly generated once; stochastic development comparison, not an isolated causal prompt ablation',
        'docs':['https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses',
                'https://developers.openai.com/api/docs/models/gpt-5.6-terra'],
        'freeze_sha256':sha(N/'FREEZE.json')})
    save(N/'PROTOCOL_BINDING.json',{'sha256':sha(N/'PROTOCOL.json')})
    save(N/'PROGRESS.json',{'status':'prepared','pid':None,'pages':{}})
    print({'status':'prepared','pages':PAGES,'initial_stages':count,'physical_cap':CAP})


def generate(client,page,entry):
    folder=N/('page-'+page);groups=entry['preflight']['groups']
    overview=[('canonical application viewport',Path(entry['receipt']['reference']))]
    shrows=[];background=None;stages=[]
    for index,chunk in enumerate(base.batches(groups,12),1):
        value,meta=stage(client,folder,page,'shallow',index,entry,chunk,overview,background=background,model=MODEL,source_advances=read(CACHE/(page+'.json')))
        shrows+=value['groups'];background=value['background'];stages.append(meta)
    sh=base.check(check_shallow({'schema':'uniui-shallow-v2','background':background,'groups':shrows},groups))
    save(folder/'shallow.json',sh);locals_=[]
    for index,chunk in enumerate(base.batches(groups,3),1):
        ids={g['id'] for g in chunk};sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
        images=overview+[(g['id']+' canonical crop',folder/'crops'/(g['id']+'.png')) for g in chunk]
        value,meta=stage(client,folder,page,'local',index,entry,chunk,images,sub,model=MODEL,source_advances=read(CACHE/(page+'.json')))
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
            client=Client()
            for page in PAGES:
                progress['current_page']=page;save(N/'PROGRESS.json',progress)
                try:result=generate(client,page,read(N/'SOURCES.json')[page])
                except TerminalBatch as exc:
                    result={'page':page,'status':'generation_failed','error':str(exc),'render_folder':None,'metrics':None}
                progress['pages'][page]=result;save(N/('page-'+page)/'RESULT.json',result);save(N/'PROGRESS.json',progress)
            verify();progress['status']='generation_complete_metrics_pending'
            save(N/'METRIC_INPUTS.json',{'sources':str(N/'SOURCES.json'),'rows':[
                {'model':MODEL,'page':p,'arm':'initial_accepted_DSL','render_folder':progress['pages'][p]['render_folder']} for p in PAGES]})
        except Exception as exc:
            progress.update(status='stopped',error=type(exc).__name__+':'+str(exc))
            save(N/'LOCAL_STOP.json',{'error':progress['error']});raise
        finally:
            if client:client.close()
            progress['pid']=None;save(N/'PROGRESS.json',progress)


if __name__=='__main__':
    import sys
    {'prepare':prepare,'run':run}[sys.argv[1]]()
