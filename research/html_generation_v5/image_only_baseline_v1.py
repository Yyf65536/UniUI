"""Frozen whole-image single-generation HTML baseline; no perception input."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from threading import Event
import argparse,base64,fcntl,json,subprocess
from PIL import Image
from viewport_v4.common import ROOT,read,save,sha
from viewport_v3.errors import parse_json
from viewport_v3_live.client import StopRun,TerminalBatch
from viewport_v8.probe import system_proxy
from paper_pipeline_v1.clients import ScopedClient
from paper_pipeline_html_v1.overall_ten import safe_static,score
from paper_pipeline_html_v1.generation_summary import compare
from .clients_v20 import OfficialClient,LegacyClient

OUT=ROOT/'outputs/html20-image-only-v1-20261110'
PAGES=['1492','1963','2818']
MODELS=['gpt-5.6-luna','glm-5.3-flash','deepseek-v4.1-flash']
CAPS=dict(zip(MODELS,[16384,16384,32768]))
PROMPT='''Recreate the supplied screenshot as one complete, standalone static HTML document with CSS. Match the entire visible page faithfully at the specified viewport. Preserve all visible text and controls, column and grid arrangements, typography, line wrapping, colors, backgrounds, borders, spacing and alignment. Use semantic HTML and any suitable CSS layout, including positioned elements when helpful. Use embedded or inline CSS and locally available fonts. Reproduce visible artwork placeholders with CSS shapes and their visible colors. Do not omit repeated items or replace text with summaries.
The output must be self-contained: no JavaScript, SVG, images, embedded assets, network resources, external stylesheets or web fonts. Do not embed the reference screenshot. Links may use href="#". Return exactly one JSON object with the html field containing the full HTML document, with no Markdown fences or explanation.
'''


def request(model,source,canvas):
    body=dict(model=model,reasoning={'effort':'low'},max_output_tokens=CAPS[model],store=False,
        input=[dict(role='user',content=[dict(type='input_text',text=PROMPT+f'Viewport: {canvas[0]} by {canvas[1]} CSS pixels.'),
            dict(type='input_image',image_url='data:image/png;base64,'+base64.b64encode(source.read_bytes()).decode(),detail='high')])],
        text={'format':{'type':'json_schema','name':'image_only_html','strict':True,'schema':{
            'type':'object','properties':{'html':{'type':'string','minLength':1}},'required':['html'],'additionalProperties':False}}})
    return body,[dict(label='original full screenshot',path=str(source),sha256=sha(source))]


def decode(text):
    value,issues=parse_json(text,'image_only_html')
    if issues or not isinstance(value,dict) or set(value)!={'html'} or not isinstance(value['html'],str):
        raise ValueError('IMAGE_ONLY_HTML_ENVELOPE:'+str(issues))
    safe_static(value['html']);return value['html']


def render(folder,html,entry,node):
    file=folder/'index.html';file.write_text(html)
    subprocess.run([node,str(ROOT/'renderers/html-layout-render.js'),str(file),str(folder/'render'),
        *map(str,entry['receipt']['canvas'])],check=True,capture_output=True,timeout=90)
    return dict(status='rendered',folder=str(folder),ssim=score(folder,entry))


def prepare(node):
    assert not OUT.exists()
    proof=ROOT/'outputs/html-image-only-v1-offline-20261110';proof.mkdir(exist_ok=False)
    prior=read(ROOT/'outputs/html20-v11-matched-20261110/PROTOCOL.json')
    cases=read(ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence/SOURCES.json')
    sources={p:cases[p]['entry'] for p in PAGES};checks=[]
    for p,entry in sources.items():
        source=Path(entry['receipt']['reference']);canvas=entry['receipt']['canvas']
        assert sha(source)==entry['receipt']['reference_sha256']
        with Image.open(source) as im:assert list(im.size)==canvas
        for m in MODELS:
            body,images=request(m,source,canvas);content=body['input'][0]['content']
            assert len(content)==2 and len(images)==1 and content[1]['type']=='input_image'
            assert content[0]['text']==PROMPT+f'Viewport: {canvas[0]} by {canvas[1]} CSS pixels.'
            assert body['max_output_tokens']==prior['wire_max_tokens'][m]
            checks.append(dict(page=p,model=m,source_sha256=sha(source),image_count=1,
                generated_evidence_fields=0,max_output_tokens=body['max_output_tokens']))
    fixture=proof/'fixture';fixture.mkdir()
    html=decode(json.dumps({'html':'<!doctype html><html><head><meta charset="utf-8"><style>body{margin:0;background:#fff;font:16px Arial}main{margin:24px;display:grid;grid-template-columns:120px 1fr;gap:20px}h1{font-size:24px}aside{border-right:1px solid #aaa}a{color:#246}</style></head><body><main><aside>Navigation</aside><section><h1>Image-only fixture</h1><p>Complete paragraph with <a href="#">a link</a>.</p></section></main></body></html>'}))
    (fixture/'index.html').write_text(html)
    subprocess.run([node,str(ROOT/'renderers/html-layout-render.js'),str(fixture/'index.html'),str(fixture/'render'),'640','240'],check=True,capture_output=True,timeout=90)
    browser=read(fixture/'render/GeneratedScreen.json');assert not browser['externalRequests']
    rejected=0
    for value in ['{}',json.dumps({'html':'<html><script>bad()</script></html>'}),json.dumps({'html':'<html><img src="https://example.com/a"></html>'})]:
        try:decode(value)
        except ValueError:rejected+=1
    assert rejected==3
    helpers=[Path(__file__).resolve(),ROOT/'research/html_generation_v5/clients_v20.py',ROOT/'renderers/html-layout-render.js',
        ROOT/'research/paper_pipeline_html_v1/overall_ten.py',ROOT/'outputs/html-v20-retry-check-20261110/RESULT.json']
    save(proof/'RESULT.json',dict(status='passed',new_api_calls=0,requests=checks,fixture_browser_passed=True,
        invalid_payload_rejections=rejected,bindings={str(p):sha(p) for p in helpers}))
    OUT.mkdir();save(OUT/'SOURCES_FOR_EVALUATION_ONLY.json',sources)
    bindings={str(p):sha(p) for p in helpers+[proof/'RESULT.json',OUT/'SOURCES_FOR_EVALUATION_ONLY.json']}
    for entry in sources.values():
        p=Path(entry['receipt']['reference']);bindings[str(p)]=sha(p)
    save(OUT/'PROTOCOL.json',dict(status='authorized_prepared',created_utc=datetime.now(timezone.utc).isoformat(),
        authorization_reference='User2026-11-10: continue work and asks for the most direct screenshot-only comparison; existing paid fixed20/3-model scope.',
        pages=PAGES,models=MODELS,arm='image_only_single_generation',input_bindings=bindings,
        release_manifest=prior['release_manifest'],release_sha256=prior['release_sha256'],wire_max_tokens=CAPS,
        one_logical_generation_per_page=True,physical_attempts_per_page_cap=3,total_physical_cap=27,
        sdk_retries=0,reasoning_effort='low',prompt=PROMPT,source_scope='One original full screenshot and canvas dimensions only; no OCR, crops, grouping, plans, font measurements, model previews or reference HTML supplied.',
        retry_policy='Same bounded V20 transient retry policy, at most3 identical physical attempts. Length terminals, invalid output and low quality do not trigger another generation.',
        asset_policy='Same self-contained static HTML/CSS restrictions as the existing whole-page evidence control; source screenshot embedding and external assets forbidden.',
        budget_interpretation='Per-call output ceilings match existing arms; this single-generation baseline does NOT match the total inference budget of grouped multi-step methods. Report actual calls/tokens and failures separately.',
        evaluation='Same14 native-resolution whole-frame metrics; source OCR generated only inside offline evaluation. Compare retainedV11 and shared-inputHTML on the same3 pages; V22 remains a separate rejected/experimental candidate.',
        adoption='Baseline characterization, not method selection. Keep all9 outcomes. No page/model best-of selection. No automatic20-page expansion.',
        sources_for_evaluation_only=str(OUT/'SOURCES_FOR_EVALUATION_ONLY.json'),offline_proof=str(proof/'RESULT.json')))
    print(dict(status='prepared',new_api_calls=0,output=str(OUT)),flush=True)


def run(node):
    manifest=OUT/'PROTOCOL.json';p=read(manifest);digest=sha(manifest)
    assert all(sha(f)==h for f,h in p['input_bindings'].items())
    sources=read(p['sources_for_evaluation_only']);proxy=system_proxy();stopped={m:Event() for m in MODELS}
    with (OUT/'run.lock').open('a') as runlock:
        fcntl.flock(runlock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def one(model,page):
            folder=OUT/model/f'page-{page}';folder.mkdir(parents=True,exist_ok=True)
            resultfile=folder/'RESULT.json'
            if resultfile.exists():return read(resultfile)
            if stopped[model].is_set():
                result=dict(model=model,page=page,status='blocked',reason='MODEL_PROVIDER_STOP',physical_calls=0,logical_calls=0)
                save(resultfile,result);return result
            with (folder/'process.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                raw=OfficialClient(folder,model,3,proxy) if model.startswith('gpt-') else LegacyClient(folder,model,3)
                client=ScopedClient(raw,lock,manifest,digest,p,model,'image_only')
                try:
                    if client.events():raise StopRun('PREVIOUS_REQUEST_REQUIRES_OFFLINE_RECOVERY_NOT_RESEND')
                    entry=sources[page];body,images=request(model,Path(entry['receipt']['reference']),entry['receipt']['canvas'])
                    text,_=client.call(f'p{page}-imageonly-v1',body,images)
                    (folder/'response.txt').write_text(text)
                    result=render(folder,decode(text),entry,node)
                except (StopRun,TerminalBatch,ValueError,AssertionError,subprocess.SubprocessError) as e:
                    if isinstance(e,StopRun):stopped[model].set()
                    result=dict(status='failed',reason=type(e).__name__+':'+str(e))
                finally:
                    events=client.events();client.close()
                result.update(model=model,page=page,physical_calls=sum(e['event']=='started' for e in events),logical_calls=len({e['stage'] for e in events if e['event']=='started'}))
                save(resultfile,result);print(model,page,result['status'],result.get('ssim'),flush=True);return result
        with ThreadPoolExecutor(max_workers=3) as pool:
            results=list(pool.map(lambda t:one(*t),[(m,p) for p in PAGES for m in MODELS]))
        save(OUT/'GENERATION_SUMMARY.json',dict(rows=results,success=sum(r['status']=='rendered' for r in results),planned=9))


def finish():
    p=read(OUT/'PROTOCOL.json');sources=read(p['sources_for_evaluation_only']);rows=[]
    for model in MODELS:
        for page in PAGES:
            file=OUT/model/f'page-{page}/RESULT.json';r=read(file)
            rows.append(dict(model=model,page=page,arm='image_only',render_status=r['status'],render_folder=r.get('folder'),result_file=str(file),result_sha256=sha(file)))
    inp=OUT/'METRIC_INPUT.json';save(inp,dict(rows=rows,sources=p['sources_for_evaluation_only']))
    subprocess.run([__import__('sys').executable,str(ROOT/'outputs/html-paper-v1-matched-metrics-20261109/measure_html.py'),str(inp),str(OUT/'metrics')],check=True)
    measured=read(OUT/'metrics/RESULTS.json');prior=read(ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json')
    results=[]
    for model in MODELS:
        direct={r['page']:r for r in measured['rows'] if r['model']==model}
        old=lambda arm:{r['page']:r for r in prior['rows'] if r['model']==model and r['arm']==arm and r['page'] in PAGES}
        results.append(dict(model=model,image_only_success=sum(r['render_status']=='rendered' for r in direct.values()),planned=3,
            retained_v11_full_vs_image_only=compare(old('full'),direct),shared_input_html_vs_image_only=compare(old('direct_groups'),direct),
            retained_v11_raw_vs_image_only=compare(old('raw'),direct)))
    events=[json.loads(s) for f in OUT.rglob('requests.jsonl') for s in f.read_text().splitlines()]
    started={e['request_id'] for e in events if e['event']=='started'};ended={e['request_id'] for e in events if e['event'] in ('failed','completed')}
    assert not started-ended
    save(OUT/'COMPARISON.json',dict(pages=PAGES,by_model=results,physical_calls=len(started),events=events,inflight=[],billed_cost_usd=None,
        interpretation=p['budget_interpretation'],new_model_output_selection=False,prior_results_unchanged=True,
        bindings={str(f):sha(f) for f in [OUT/'PROTOCOL.json',OUT/'metrics/RESULTS.json',ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json']}))
    print('IMAGE_ONLY_COMPARISON_READY',flush=True)


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('operation',choices=['prepare','run','finish']);a.add_argument('node',nargs='?');v=a.parse_args()
    if v.operation=='finish':finish()
    else:globals()[v.operation](v.node)
