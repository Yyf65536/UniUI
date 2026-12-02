"""Complete the original20 image-only baseline; reuse every fixed pilot output."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event,BoundedSemaphore
from datetime import datetime,timezone
from pathlib import Path
import argparse,fcntl,json,subprocess,sys
from viewport_v4.common import ROOT,read,save,sha
from viewport_v3_live.client import StopRun
from viewport_v8.probe import system_proxy
from paper_pipeline_v1.clients import ScopedClient
from paper_pipeline_v1.requests import official_body,legacy_messages
from .clients_v20 import OfficialClient,LegacyClient
from .image_only_baseline_v1 import OUT as OLD,PAGES as PILOT,MODELS,CAPS,request,decode,render
from .image_only_adapter_recovery_v1 import OUT as RECOVERY

OUT=ROOT/'outputs/html20-image-only-full20-20261110'


def prepare():
    assert not OUT.exists()
    cases_file=ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence/SOURCES.json';cases=read(cases_file)
    old=read(OLD/'PROTOCOL.json');pilot=ROOT/'outputs/html20-image-only-comparison-20261110/COMPARISON.json'
    manual=pilot.parent/'MANUAL_VISUAL_REVIEW.json'
    assert read(manual)['status']=='reviewed' and all(m['image_only_success']==3 for m in read(pilot)['models'])
    assert all(sha(f)==h for f,h in read(pilot)['bindings'].items())
    pages=list(cases);assert len(pages)==20
    sources={p:c['entry'] for p,c in cases.items()};checks=[];mapping={m:{} for m in MODELS}
    for page,entry in sources.items():
        source=Path(entry['receipt']['reference']);assert sha(source)==entry['receipt']['reference_sha256']
        for model in MODELS:
            body,images=request(model,source,entry['receipt']['canvas']);body['max_output_tokens']=16384
            converted=official_body(body) if model.startswith('gpt-') else legacy_messages(body)
            assert len(images)==1
            checks.append(dict(model=model,page=page,one_original_image=True,transport_translation_pass=True,wire_output_cap=CAPS[model]))
            if page in PILOT:
                prior=(RECOVERY if model.startswith('deepseek') else OLD)/model/f'page-{page}/RESULT.json'
                mapping[model][page]=dict(result_file=str(prior),sha256=sha(prior),reused=True)
            else:mapping[model][page]=dict(result_file=str(OUT/model/f'page-{page}/RESULT.json'),reused=False)
    OUT.mkdir();sources_file=OUT/'SOURCES_FOR_EVALUATION_ONLY.json';save(sources_file,sources)
    save(OUT/'OFFLINE_REQUEST_CHECKS.json',dict(status='passed',new_api_calls=0,checks=checks))
    bound=[Path(__file__).resolve(),Path(__file__).with_name('finish_image_only_twenty_v1.py'),cases_file,pilot,manual,
        OLD/'PROTOCOL.json',RECOVERY/'PROTOCOL.json',sources_file,OUT/'OFFLINE_REQUEST_CHECKS.json']
    bindings=dict(old['input_bindings']);bindings.update({str(f):sha(f) for f in bound})
    for entry in sources.values():bindings[entry['receipt']['reference']]=sha(entry['receipt']['reference'])
    for model in MODELS:
        for page in PILOT:
            item=mapping[model][page];bindings[item['result_file']]=item['sha256']
    p=dict(old,created_utc=datetime.now(timezone.utc).isoformat(),pages=pages,new_pages=[p for p in pages if p not in PILOT],
        input_bindings=bindings,sources_for_evaluation_only=str(sources_file),result_mapping=mapping,
        authorization_reference='Existing user-authorized fixed20/3-model paid scope; user2026-11-10 requested continuing and the screenshot-only Direct comparison. Complete all20 after input/render pilot validation.',
        one_logical_generation_per_page=True,new_logical_calls_planned=51,total_new_physical_cap=153,
        reused_completed_pilot_cells=9,reused_calls_are_not_new_charges=True,
        expansion_rule='Complete every original20 page, irrespective which method wins. All9 pilot outputs reused; original local adapter failures preserved. No source-page or output selection.',
        budget_interpretation='Same per-call caps, unequal total inference budget. This is the explicit image-only single-generation baseline alongside the unchanged shared-inputHTML control, not a replacement of that control.')
    save(OUT/'PROTOCOL.json',p);print('FULL20_IMAGE_ONLY_PREPARED',flush=True)


def run(node):
    manifest=OUT/'PROTOCOL.json';p=read(manifest);digest=sha(manifest)
    assert all(sha(f)==h for f,h in p['input_bindings'].items())
    sources=read(p['sources_for_evaluation_only']);proxy=system_proxy();slots={m:BoundedSemaphore(2) for m in MODELS};stopped={m:Event() for m in MODELS}
    with (OUT/'run.lock').open('a') as runlock:
        fcntl.flock(runlock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def one(model,page):
            folder=OUT/model/f'page-{page}';folder.mkdir(parents=True,exist_ok=True);resultfile=folder/'RESULT.json'
            if resultfile.exists():return read(resultfile)
            with slots[model]:
                if stopped[model].is_set():
                    result=dict(model=model,page=page,status='blocked',reason='MODEL_PROVIDER_STOP',physical_calls=0,logical_calls=0)
                    save(resultfile,result);return result
                with (folder/'process.lock').open('a') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    raw=OfficialClient(folder,model,3,proxy) if model.startswith('gpt-') else LegacyClient(folder,model,3)
                    client=ScopedClient(raw,lock,manifest,digest,p,model,'image_only')
                    try:
                        if client.events():raise StopRun('PRIOR_REQUEST_REQUIRES_OFFLINE_RECOVERY')
                        entry=sources[page];body,images=request(model,Path(entry['receipt']['reference']),entry['receipt']['canvas']);body['max_output_tokens']=16384
                        text,_=client.call(f'p{page}-imageonly-v1',body,images);(folder/'response.txt').write_text(text)
                        result=render(folder,decode(text),entry,node)
                    except Exception as error:
                        if isinstance(error,StopRun):stopped[model].set()
                        result=dict(status='failed',reason=type(error).__name__+':'+str(error))
                    finally:events=client.events();client.close()
                    result.update(model=model,page=page,physical_calls=sum(e['event']=='started' for e in events),logical_calls=len({e['stage'] for e in events if e['event']=='started'}))
                    save(resultfile,result);print(model,page,result['status'],result.get('ssim'),flush=True);return result
        with ThreadPoolExecutor(max_workers=6) as pool:rows=list(pool.map(lambda t:one(*t),[(m,page) for page in p['new_pages'] for m in MODELS]))
        save(OUT/'NEW_GENERATION_SUMMARY.json',dict(rows=rows,planned=51,new_physical_calls=sum(r['physical_calls'] for r in rows)))
    subprocess.run([sys.executable,'-m','html_generation_v5.finish_image_only_twenty_v1'],cwd=ROOT,check=True)


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('operation',choices=['prepare','run']);a.add_argument('node',nargs='?');v=a.parse_args()
    if v.operation=='prepare':prepare()
    else:run(v.node)
