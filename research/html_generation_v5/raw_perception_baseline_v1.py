"""Original screenshot + native OCR lines + unmodified UIED, without DSL preparation."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from threading import BoundedSemaphore,Event
from pathlib import Path
import argparse,fcntl,json,subprocess,sys
from viewport_v4.common import ROOT,read,save,sha
from viewport_v3_live.client import StopRun
from viewport_v8.probe import system_proxy
from paper_pipeline_v1.clients import ScopedClient
from paper_pipeline_v1.requests import official_body,legacy_messages
from .clients_v20 import OfficialClient,LegacyClient
from .image_only_baseline_v1 import PAGES,MODELS,CAPS,request as image_request,decode,render

OUT=ROOT/'outputs/html20-raw-perception-v1-20261110'
GUIDE='\nAdditional input consists only of native OCR line detections and the direct UIED detector output. They may contain recognition errors or overlapping detections; the screenshot is authoritative. These observations are not a layout plan. OCR boxes are original screenshot pixel [x,y,width,height]; UIED positions use the pixel coordinate fields present in its output.\n'


def raw_input(page,source,canvas):
    candidates=[ROOT/f'outputs/html-paper-v1-dev5-20261109/vision-{page}.json',
        ROOT/f'outputs/html-paper-v1-compact-10-dev-20261109/ocr/vision-{page}.json',
        ROOT/f'outputs/html20-v5-inputs-20261110/source/{page}/vision.json']
    files=[f for f in candidates if f.exists()];assert len(files)==1,(page,files)
    ocr_file=files[0];ocr=read(ocr_file)
    assert ocr['source_sha256']==sha(source) and ocr['source_size']==canvas
    rows=[{key:item[key] for key in ['id','text','confidence','box']} for item in ocr['observations']]
    uied=ROOT.parent/'web_datasets/uied'/f'{page}.json';raw=uied.read_text();parsed=json.loads(raw)
    assert parsed['img_shape'][:2]==[canvas[1],canvas[0]]
    return dict(ocr_lines=rows,uied_raw_text=raw,ocr_file=str(ocr_file),ocr_sha256=sha(ocr_file),
        uied_file=str(uied),uied_sha256=sha(uied),source_file=str(source),source_sha256=sha(source),canvas=canvas)


def request(model,item):
    body,images=image_request(model,Path(item['source_file']),item['canvas'])
    body['max_output_tokens']=16384 # Inherited adapter envelope; clients_v20 uses DeepSeek32768 on the wire.
    body['input'][0]['content'].append(dict(type='input_text',text=GUIDE+
        'NATIVE_OCR_LINES='+json.dumps(item['ocr_lines'],ensure_ascii=False,separators=(',',':'))+
        '\nDIRECT_UIED_OUTPUT='+item['uied_raw_text']))
    return body,images


def prepare():
    assert not OUT.exists();OUT.mkdir()
    original=ROOT/'outputs/html20-image-only-v1-20261110/PROTOCOL.json';base=read(original)
    cases_file=ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence/SOURCES.json';cases=read(cases_file)
    inputs={};checks=[];bindings={**base['input_bindings'],str(original):sha(original),str(cases_file):sha(cases_file)}
    for page,case in cases.items():
        entry=case['entry'];source=Path(entry['receipt']['reference']);item=raw_input(page,source,entry['receipt']['canvas']);inputs[page]=item
        native=read(item['ocr_file']);assert len(item['ocr_lines'])==len(native['observations'])
        assert all(row=={k:ob[k] for k in ['id','text','confidence','box']} for row,ob in zip(item['ocr_lines'],native['observations']))
        for model in MODELS:
            body,images=request(model,item);wire=official_body(body) if model.startswith('gpt-') else legacy_messages(body)
            assert len(images)==1 and images[0]['sha256']==item['source_sha256']
            texts=[x['text'] for x in body['input'][0]['content'] if x['type']=='input_text']
            assert len(texts)==2 and texts[1].split('\nDIRECT_UIED_OUTPUT=',1)[1]==Path(item['uied_file']).read_text()
            assert all(key not in ''.join(texts) for key in ['SHARED_SOURCE_EVIDENCE','SOURCE_AND_PLAN','font_hypotheses','content_envelope_xyxy','source_text_starts','source_tracks','ownership_xyxy'])
            checks.append(dict(page=page,model=model,original_full_images=1,raw_ocr_lines=len(item['ocr_lines']),
                uied_components=len(json.loads(item['uied_raw_text'])['compos']),uied_bytes_unchanged=True,ocr_line_values_order_and_count_unchanged=True,adapter_translation_passed=True))
        for key in ['source_file','ocr_file','uied_file']:bindings[item[key]]=sha(item[key])
    save(OUT/'RAW_INPUTS.json',inputs)
    save(OUT/'SOURCES_FOR_EVALUATION_ONLY.json',{page:case['entry'] for page,case in cases.items()})
    save(OUT/'OFFLINE_INPUT_AUDIT.json',dict(status='passed',new_api_calls=0,requests_checked=60,checks=checks,
        ocr_projection='Only native line id,text,confidence,box. Every original observation is preserved in native order. Character boxes and engine bookkeeping are not sent. No filtering, sorting, merging, coordinate rounding/clamping or OCR spelling correction.',
        uied_projection='Complete original UIED JSON text, unmodified. No derived ownership, groups, fonts, color measurements, tracks, plans or generated DSL evidence.',
        output_contract_and_renderer='Exactly the validated image-only baseline HTML envelope, static validator and renderer. No output rewrite or additional render feedback.'))
    for f in [Path(__file__).resolve(),Path(__file__).with_name('finish_raw_perception_v1.py'),
        Path(__file__).with_name('image_only_baseline_v1.py'),Path(__file__).with_name('clients_v20.py'),
        Path(__file__).with_name('raw_perception_viewer_v1.html'),Path(__file__).with_name('check_raw_perception_v1.cjs'),
        OUT/'RAW_INPUTS.json',OUT/'SOURCES_FOR_EVALUATION_ONLY.json',OUT/'OFFLINE_INPUT_AUDIT.json']:
        bindings[str(f)]=sha(f)
    p=dict(base,created_utc=datetime.now(timezone.utc).isoformat(),pages=PAGES,models=MODELS,input_bindings=bindings,
        authorization_reference='User2026-11-10 explicitly assigns curated perception JSON to DSL generation and requests ablation control receive only raw OCR and direct UIED outputs; existing fixed20/3-model paid scope.',
        arm='raw_ocr_uied_single_generation',raw_inputs=str(OUT/'RAW_INPUTS.json'),sources_for_evaluation_only=str(OUT/'SOURCES_FOR_EVALUATION_ONLY.json'),
        source_scope='One full screenshot, native OCR line values and original UIED JSON only. No group crops, ownership reconciliation, shallow plan, source font/ink/track measurements or model previews.',
        one_logical_generation_per_page=True,total_physical_cap=27,
        ablation_scope='Remove the organized evidence/DSL preparation and downstream DSL-specific path together. Compare to image-only with the same one-call/per-call budget. FullV11 comparison retains unequal total inference budget; not a strict single-module causal ablation.',
        control_labels={'image_only':'Image-only Direct','raw_perception':'Raw OCR+UIED → HTML','curated_evidence':'Curated-evidence HTML diagnostic control','full':'Full executable DSL pipeline'},
        curated_json_belongs_to_dsl_generation=True,previous_curated_evidence_results_read_only=True,
        adoption='All9 fixed pilot outcomes retained irrespective winner. No automatic20 expansion. Freeze and inspect before completing the remaining original20.')
    save(OUT/'PROTOCOL.json',p);print('RAW_PERCEPTION_PILOT_PREPARED',flush=True)


def run(node):
    protocol=OUT/'PROTOCOL.json';p=read(protocol);digest=sha(protocol)
    assert all(sha(f)==h for f,h in p['input_bindings'].items())
    inputs=read(p['raw_inputs']);sources=read(p['sources_for_evaluation_only']);proxy=system_proxy()
    slots={m:BoundedSemaphore(1) for m in MODELS};stopped={m:Event() for m in MODELS}
    with (OUT/'run.lock').open('a') as runlock:
        fcntl.flock(runlock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def one(model,page):
            folder=OUT/model/f'page-{page}';folder.mkdir(parents=True,exist_ok=True);resultfile=folder/'RESULT.json'
            if resultfile.exists():return read(resultfile)
            with slots[model]:
                if stopped[model].is_set():
                    result=dict(status='blocked',reason='MODEL_PROVIDER_STOP',model=model,page=page,physical_calls=0,logical_calls=0);save(resultfile,result);return result
                with (folder/'process.lock').open('a') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    raw=OfficialClient(folder,model,3,proxy) if model.startswith('gpt-') else LegacyClient(folder,model,3)
                    client=ScopedClient(raw,lock,protocol,digest,p,model,'raw_perception')
                    try:
                        if client.events():raise StopRun('PRIOR_REQUEST_REQUIRES_OFFLINE_RECOVERY')
                        body,images=request(model,inputs[page]);text,_=client.call(f'p{page}-rawperception-v1',body,images)
                        (folder/'response.txt').write_text(text);result=render(folder,decode(text),sources[page],node)
                    except Exception as error:
                        if isinstance(error,StopRun):stopped[model].set()
                        result=dict(status='failed',reason=type(error).__name__+':'+str(error))
                    finally:events=client.events();client.close()
                    result.update(model=model,page=page,physical_calls=sum(e['event']=='started' for e in events),logical_calls=len({e['stage'] for e in events if e['event']=='started'}))
                    save(resultfile,result);print(model,page,result['status'],result.get('ssim'),flush=True);return result
        with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(lambda t:one(*t),[(m,page) for page in PAGES for m in MODELS]))
        save(OUT/'GENERATION_SUMMARY.json',dict(rows=rows,planned=9,success=sum(r['status']=='rendered' for r in rows)))
    subprocess.run([sys.executable,'-m','html_generation_v5.finish_raw_perception_v1'],cwd=ROOT,check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('operation',choices=['prepare','run']);p.add_argument('node',nargs='?');a=p.parse_args()
    if a.operation=='prepare':prepare()
    else:run(a.node)
