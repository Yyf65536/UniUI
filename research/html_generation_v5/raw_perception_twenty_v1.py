"""Complete the raw-detector control on all original20 pages, reusing all pilot outcomes."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event,BoundedSemaphore
from datetime import datetime,timezone
from pathlib import Path
import argparse,fcntl,subprocess,sys
from viewport_v4.common import ROOT,read,save,sha
from viewport_v3_live.client import StopRun
from viewport_v8.probe import system_proxy
from paper_pipeline_v1.clients import ScopedClient
from paper_pipeline_v1.requests import official_body,legacy_messages
from .clients_v20 import OfficialClient,LegacyClient
from .raw_perception_baseline_v1 import OUT as PILOT_RUN,PAGES as PILOT,MODELS,CAPS,request,decode,render

OUT=ROOT/'outputs/html20-raw-perception-full20-20261110'


def prepare():
    assert not OUT.exists()
    old=read(PILOT_RUN/'PROTOCOL.json');inputs=read(old['raw_inputs']);sources=read(old['sources_for_evaluation_only'])
    pilot=ROOT/'outputs/html20-raw-perception-comparison-20261110/COMPARISON.json';manual=pilot.parent/'MANUAL_VISUAL_REVIEW.json'
    assert read(manual)['status']=='reviewed'
    assert read(pilot.parent/'ACTUAL_INPUT_AUDIT.json')['status']=='passed'
    assert read(pilot.parent/'VIEWER_QA.json')['status']=='passed'
    assert all(sha(f)==h for f,h in read(pilot)['bindings'].items())
    assert all(sha(f)==h for f,h in old['input_bindings'].items())
    pages=list(inputs);assert len(pages)==20 and set(pages)==set(sources)
    mapping={m:{} for m in MODELS};checks=[]
    for page in pages:
        for model in MODELS:
            body,images=request(model,inputs[page]);wire=official_body(body) if model.startswith('gpt-') else legacy_messages(body)
            assert len(images)==1 and images[0]['sha256']==inputs[page]['source_sha256']
            checks.append(dict(page=page,model=model,adapter_passed=True,raw_input_frozen=True,wire_output_cap=CAPS[model]))
            if page in PILOT:
                f=PILOT_RUN/model/f'page-{page}/RESULT.json'
                mapping[model][page]=dict(result_file=str(f),sha256=sha(f),reused=True)
            else:mapping[model][page]=dict(result_file=str(OUT/model/f'page-{page}/RESULT.json'),reused=False)
    OUT.mkdir();save(OUT/'OFFLINE_REQUEST_CHECKS.json',dict(status='passed',new_api_calls=0,checks=checks))
    bound=[Path(__file__).resolve(),Path(__file__).with_name('finish_raw_perception_twenty_v1.py'),Path(__file__).with_name('raw_perception_twenty_viewer_v1.html'),
        PILOT_RUN/'PROTOCOL.json',pilot,manual,pilot.parent/'ACTUAL_INPUT_AUDIT.json',pilot.parent/'VIEWER_QA.json',OUT/'OFFLINE_REQUEST_CHECKS.json']
    bindings=dict(old['input_bindings']);bindings.update({str(f):sha(f) for f in bound})
    for model in MODELS:
        for page in PILOT:
            item=mapping[model][page];bindings[item['result_file']]=item['sha256']
    p=dict(old,created_utc=datetime.now(timezone.utc).isoformat(),pages=pages,new_pages=[p for p in pages if p not in PILOT],input_bindings=bindings,
        result_mapping=mapping,authorization_reference='User2026-11-10 requests rawOCR/UIED control; standing authorized original20/3-model scope. Complete this control uniformly after input/render pilot audit.',
        new_logical_calls_planned=51,total_physical_cap=153,total_new_physical_cap=153,reused_completed_pilot_cells=9,
        adoption='Control characterization only, no change to selectedV11. All original20 completed regardless winners; reuse every pilot outcome including any failure. No outcome-based page selection.',
        expansion_rule='Input boundary and execution verification, not superiority gate. New primary raw control is completed on exactly the same20; previous curated control remains a separate diagnostic.',
        actual_budget_note='Image-only and raw-perception each one logical full-page generation. GroupedV11 has larger total budget; no matched-total-budget claim.')
    save(OUT/'PROTOCOL.json',p);print('FULL20_RAW_PERCEPTION_PREPARED',flush=True)


def run(node):
    protocol=OUT/'PROTOCOL.json';p=read(protocol);digest=sha(protocol)
    assert all(sha(f)==h for f,h in p['input_bindings'].items())
    inputs=read(p['raw_inputs']);sources=read(p['sources_for_evaluation_only']);proxy=system_proxy()
    slots={m:BoundedSemaphore(2) for m in MODELS};stopped={m:Event() for m in MODELS}
    with (OUT/'run.lock').open('a') as runlock:
        fcntl.flock(runlock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def one(model,page):
            folder=OUT/model/f'page-{page}';folder.mkdir(parents=True,exist_ok=True);resultfile=folder/'RESULT.json'
            if resultfile.exists():return read(resultfile)
            with slots[model]:
                if stopped[model].is_set():
                    r=dict(status='blocked',reason='MODEL_PROVIDER_STOP',model=model,page=page,physical_calls=0,logical_calls=0);save(resultfile,r);return r
                with (folder/'process.lock').open('a') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    raw=OfficialClient(folder,model,3,proxy) if model.startswith('gpt-') else LegacyClient(folder,model,3)
                    client=ScopedClient(raw,lock,protocol,digest,p,model,'raw_perception')
                    try:
                        if client.events():raise StopRun('PRIOR_REQUEST_REQUIRES_OFFLINE_RECOVERY')
                        body,images=request(model,inputs[page]);text,_=client.call(f'p{page}-rawperception-v1',body,images)
                        (folder/'response.txt').write_text(text);r=render(folder,decode(text),sources[page],node)
                    except Exception as error:
                        if isinstance(error,StopRun):stopped[model].set()
                        r=dict(status='failed',reason=type(error).__name__+':'+str(error))
                    finally:events=client.events();client.close()
                    r.update(model=model,page=page,physical_calls=sum(e['event']=='started' for e in events),logical_calls=len({e['stage'] for e in events if e['event']=='started'}))
                    save(resultfile,r);print(model,page,r['status'],r.get('ssim'),flush=True);return r
        with ThreadPoolExecutor(max_workers=6) as pool:rows=list(pool.map(lambda t:one(*t),[(m,page) for page in p['new_pages'] for m in MODELS]))
        save(OUT/'NEW_GENERATION_SUMMARY.json',dict(rows=rows,planned=51,new_physical_calls=sum(r['physical_calls'] for r in rows)))
    subprocess.run([sys.executable,'-m','html_generation_v5.finish_raw_perception_twenty_v1'],cwd=ROOT,check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('operation',choices=['prepare','run']);p.add_argument('node',nargs='?');a=p.parse_args()
    if a.operation=='prepare':prepare()
    else:run(a.node)
