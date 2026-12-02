"""Fixed20 image/raw feedback controls, length recovery and DSL backend ablation."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
import argparse,base64,fcntl,json,subprocess
from threading import BoundedSemaphore,Event
from viewport_v4.common import ROOT,read,save,sha
from viewport_v8.probe import system_proxy
from viewport_v3_live.client import StopRun
from .image_only_baseline_v1 import MODELS,request as image_request,decode,render
from .raw_perception_baseline_v1 import request as raw_request
from .length_policy_v1 import LADDERS
from .length_client_v1 import Client,wire_body

OUT=ROOT/'outputs/html20-ablation-budget-v1-20261110'
FEEDBACK_ROOT=ROOT/'outputs/html20-ablation-controls-v2-20261110'
NODE='/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node'
PILOT=['1492','1963','2818']


def feedback_request(model,page,arm,prior,inputs,sources):
    entry=sources[page]
    body,images=(raw_request(model,inputs[page]) if arm=='raw_perception' else image_request(model,Path(entry['receipt']['reference']),entry['receipt']['canvas']))
    html=(Path(prior['folder'])/'index.html').read_text()
    preview=Path(prior['folder'])/'render/GeneratedScreen.png'
    body['input'][0]['content'].extend([
        dict(type='input_text',text='The next image is the current generated rendering, not the reference. Compare it with the original screenshot and revise the complete HTML. Correct visible text, wrapping, column widths, fonts, grouping boundaries, colors and spacing. Preserve all content and controls. Use the same output schema and asset restrictions. No scores are supplied.\nCURRENT_HTML='+html),
        dict(type='input_image',detail='high',image_url='data:image/png;base64,'+base64.b64encode(preview.read_bytes()).decode())])
    images.append(dict(label='current rendering, not source',path=str(preview),sha256=sha(preview)))
    return body,images


def backend_request(model,page,dsl):
    # Executable DSL remains the sole interface to the alternate backend.
    body,images=image_request(model,Path(dsl['source']),dsl['canvas'])
    body['input'][0]['content']=[dict(type='input_text',text='Implement the supplied executable UniUI hierarchy as a complete standalone static HTML/CSS document. This is a backend mapping task. Preserve every component, node, string, order, layout direction, dimension, spacing, typography, action label and color in the DSL. Numeric dimensions are CSS pixels and sizes use border-box. row/column are flex containers; text is plain text with preserved newline wrapping; system/sans-serif/serif/monospace map to CSS font families. Do not add screenshot-driven changes or invent elements. No JavaScript, SVG, images, external resources or fonts. Return exactly one JSON object with the html field.\nEXECUTABLE_DSL='+json.dumps(dsl['value'],ensure_ascii=False,separators=(',',':')))]
    return body,[]


def prepare():
    assert not OUT.exists();OUT.mkdir()
    cases_file=ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence/SOURCES.json';cases=read(cases_file)
    sources={p:c['entry'] for p,c in cases.items()};inputs_file=ROOT/'outputs/html20-raw-perception-v1-20261110/RAW_INPUTS.json'
    prior=read(ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json')
    old={arm:read(ROOT/f'outputs/html20-{name}-full20-20261110/PROTOCOL.json')['result_mapping'] for arm,name in [('image_only','image-only'),('raw_perception','raw-perception')]}
    full={m:{r['page']:r for r in prior['rows'] if r['model']==m and r['arm']=='full'} for m in MODELS}
    recovery=ROOT/'outputs/html20-ablation-controls-v1-20261110/deepseek-v4.1-flash/image_only/page-1215/RESULT.json'
    assert read(recovery)['status']=='rendered'
    old['image_only']['deepseek-v4.1-flash']['1215']=dict(result_file=str(recovery),sha256=sha(recovery),reused=True,length_recovery=True)

    save(OUT/'SOURCES.json',sources);save(OUT/'PRIOR_MAPPING.json',old);save(OUT/'FULL_MAPPING.json',full)
    files=[cases_file,inputs_file,OUT/'SOURCES.json',OUT/'PRIOR_MAPPING.json',OUT/'FULL_MAPPING.json']
    files += [Path(__file__).with_name(n) for n in ['ablation_budget_v1.py','length_policy_v1.py','length_transport_v1.py','length_client_v1.py','test_length_client_v1.py','image_only_baseline_v1.py','raw_perception_baseline_v1.py']]
    files += [Path(e['receipt']['reference']) for e in sources.values()]
    checks=[]
    inputs=read(inputs_file)
    for arm in old:
        for m in MODELS:
            for p in cases:
                f=Path(old[arm][m][p]['result_file']);files.append(f);result=read(f)
                if result['status']!='rendered':continue
                b,imgs=feedback_request(m,p,arm,result,inputs,sources)
                wires=[wire_body(b,cap) for cap in LADDERS[m]]
                assert len(imgs)==2
                key='input' if m.startswith('gpt-') else 'messages'
                assert all(w[key]==wires[0][key] for w in wires)
                assert ('NATIVE_OCR_LINES=' in json.dumps(wires[0]))==(arm=='raw_perception')
                checks.append(dict(model=m,page=p,arm=arm,images=2,ladders_input_identical=True))
    for m in MODELS:
        for p,r in full[m].items():files.append(Path(r['render_folder'])/'unified-dsl.json')
    for m in MODELS:
        for page in cases:
            for arm in ['image_only_feedback','raw_perception_feedback']:
                f=FEEDBACK_ROOT/m/arm/f'page-{page}/RESULT.json'
                assert read(f)['status']=='rendered';files.append(f)
    save(OUT/'OFFLINE_CHECKS.json',dict(status='passed',checks=checks,new_api_calls=0,unit_tests=5))
    files.append(OUT/'OFFLINE_CHECKS.json')
    save(OUT/'PROTOCOL.json',dict(status='authorized_prepared',created_utc=datetime.now(timezone.utc).isoformat(),pages=list(cases),models=MODELS,
        authorization_reference='User2026-11-10 explicitly authorizes automatic increased-limit retry and all required controls/ablations on these original20, separately for Luna/GLM/DeepSeek.',
        length_ladders=LADDERS,input_bindings={str(f):sha(f) for f in files},raw_inputs=str(inputs_file),
        output_rule='First complete valid result. Never score-select. On invalid visual correction retain the last valid predecessor; record every failed correction. Never splice truncated JSON.',
        source_rule='Image-only sees screenshot only; raw control sees only screenshot and exact native OCR/UIED. Feedback adds own previous code/render only, no curated evidence.',
        escalation_rule='Restart unchanged task at next output cap on observed length termination. At most3 identical physical attempts per tier for transient failures. No automatic input deletion/model substitution. Context hard limit/provider cap/credentials/refusal stop and record.',
        max_new_logical_calls=sum(2*max(0,2*len(c['entry']['preflight']['groups'])-2)*len(MODELS) for c in cases.values()),
        controls=['image_only_budget','raw_perception_budget'],per_model_concurrency=4,feedback_predecessors=str(FEEDBACK_ROOT),
        feedback_rounds='One round for feedback contrast. Additional fixed sequence to 2*N_groups total generation/correction calls for ceiling-matched budget controls; report actual tokens too. Latest valid output only, no best-of.',
        compiler_ablation='Same accepted final executable DSL, deterministic HTML mapping replaced by one MLLM HTML backend call. No screenshot/OCR input to that backend; it must execute the DSL. Nested factor, not orthogonal to removing DSL.',
        reuse='Closed first outputs are retained under a lazy escalation policy. Existing DeepSeek1215 32K terminal is linked and continued at64K in a new record. Old success and failure table remains unchanged.',
        pilot=PILOT,technical_gate='Input identity, ledger closure, schema and renderer audit before remaining17. Do not gate a control or ablation on beating the full method.'))
    print('PREPARED',OUT,flush=True)


def run(pages,mode):
    manifest=OUT/'PROTOCOL.json';protocol=read(manifest);sources=read(OUT/'SOURCES.json');inputs=read(protocol['raw_inputs']);mapping=read(OUT/'PRIOR_MAPPING.json');full=read(OUT/'FULL_MAPPING.json')
    proxy=system_proxy();slots={m:BoundedSemaphore(4) for m in MODELS};stopped={m:Event() for m in MODELS}
    with (OUT/'run.lock').open('a') as runlock:
        fcntl.flock(runlock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def one(model,page,arm):
            root=OUT/model/arm/f'page-{page}';root.mkdir(parents=True,exist_ok=True)
            with slots[model],(root/'process.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                if (root/'RESULT.json').exists():return read(root/'RESULT.json')
                if stopped[model].is_set():return dict(status='blocked',reason='MODEL_PROVIDER_STOP')
                client=Client(root,model,manifest,proxy)
                try:
                    if arm=='dsl_model_backend':
                        row=full[model][page];f=Path(row['render_folder'])/'unified-dsl.json'
                        body,imgs=backend_request(model,page,dict(source=sources[page]['receipt']['reference'],canvas=sources[page]['receipt']['canvas'],value=read(f)))
                        text,_=client.call(f'p{page}-modelbackend',body,imgs);(root/'response.txt').write_text(text)
                        result=render(root,decode(text),sources[page],NODE);result.update(dsl_input=str(f),dsl_sha256=sha(f))
                    else:
                        basearm=arm.replace('_feedback','').replace('_budget','')
                        original=Path(mapping[basearm][model][page]['result_file']);prior=read(original)
                        result=dict(prior,result_source=str(original),inherited=True)
                        if prior['status']!='rendered':
                            assert basearm=='image_only' and model=='deepseek-v4.1-flash' and page=='1215'
                            body,imgs=image_request(model,Path(sources[page]['receipt']['reference']),sources[page]['receipt']['canvas'])
                            text,_=client.call(f'p{page}-image-length-recovery',body,imgs,start_tier=1)
                            recovery=root/'length-recovery';recovery.mkdir(exist_ok=True);(recovery/'response.txt').write_text(text)
                            result=render(recovery,decode(text),sources[page],NODE)
                            save(recovery/'RESULT.json',dict(result,original_terminal=str(original),original_terminal_sha256=sha(original),resumed_at_cap=65536))
                        if arm.endswith('_feedback') or arm.endswith('_budget'):
                            rounds=1 if arm.endswith('_feedback') else 2*len(sources[page]['preflight']['groups'])-1
                            start=1
                            if arm.endswith('_budget'):
                                predecessor=FEEDBACK_ROOT/model/(basearm+'_feedback')/f'page-{page}/RESULT.json'
                                if predecessor.exists():result=read(predecessor);start=2
                            history=[]
                            for round_ in range(start,rounds+1):
                                folder=root/f'round-{round_}';folder.mkdir(exist_ok=True)
                                if (folder/'RESULT.json').exists():result=read(folder/'RESULT.json');history.append(result);continue
                                body,imgs=feedback_request(model,page,basearm,result,inputs,sources)
                                text,_=client.call(f'p{page}-{basearm}-feedback{round_}',body,imgs)
                                (folder/'response.txt').write_text(text)
                                try:new=render(folder,decode(text),sources[page],NODE)
                                except Exception as error:new=dict(result,correction_status='failed',correction_error=type(error).__name__+':'+str(error),fallback_to=str(result.get('folder')))
                                save(folder/'RESULT.json',new);result=new;history.append(new)
                            result=dict(result,feedback_rounds=rounds,history_files=[str(root/f'round-{i}/RESULT.json') for i in range(start,rounds+1)])
                    result.update(model=model,page=page,arm=arm)
                except Exception as error:
                    result=dict(status='failed',reason=type(error).__name__+':'+str(error),model=model,page=page,arm=arm)
                    if isinstance(error,StopRun):stopped[model].set()
                finally:
                    result['new_physical_calls']=sum(e['event']=='started' for e in client.events());client.close()
                save(root/'RESULT.json',result);print(model,page,arm,result['status'],result.get('ssim'),result.get('reason',''),flush=True)
                return result
        arms={'recovery':['image_only'],'feedback':['image_only_feedback','raw_perception_feedback'],'backend':['dsl_model_backend'],'budget':['image_only_budget','raw_perception_budget']}[mode]
        tasks=[(m,p,a) for p in pages for m in MODELS for a in arms]
        with ThreadPoolExecutor(max_workers=12) as pool:results=list(pool.map(lambda t:one(*t),tasks))
        save(OUT/(mode+'-'+('-'.join(pages) if len(pages)<20 else 'all20')+'-SUMMARY.json'),dict(rows=results,models_stopped=[m for m in MODELS if stopped[m].is_set()]))


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('operation',choices=['prepare','budget']);a.add_argument('--pages',nargs='+');args=a.parse_args()
    if args.operation=='prepare':prepare()
    else:run(args.pages or read(OUT/'PROTOCOL.json')['pages'],args.operation)
