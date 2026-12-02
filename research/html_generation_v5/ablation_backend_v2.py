"""Nested compiler ablation: identical executable DSL and source canvas paint."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from threading import BoundedSemaphore,Event
import argparse,fcntl,json
from .ablation_paths_v2 import factorial_root, supplemental_roots
from viewport_v4.common import ROOT,read,save,sha
from viewport_v8.probe import system_proxy
from viewport_v3_live.client import StopRun
from uniui.fullpage_metrics import load_srgb
from paper_pipeline_html_v1 import generation_v2 as base
from .image_only_baseline_v1 import MODELS,decode,render
from .length_client_v2 import Client,wire_body
from .length_policy_v2 import LADDERS
from .method_v11 import enable_typography
from paper_pipeline_html_v1.compiler import compile_html
from paper_pipeline_html_v1.matched_ten import paint_html
from paper_pipeline_html_v1.landmarks import lower_landmarks

OUT=ROOT/'outputs/html20-ablation-backend-v2-20261110'
MODELS=['glm-5.3-flash','deepseek-v4.1-flash']
FULL=factorial_root(1,1)
NODE='/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node'
PROMPT='''Implement the supplied executable UniUI hierarchy and canvas-paint sidecar as one complete standalone static HTML/CSS document. This is a backend mapping task: preserve every node, literal string, order, component, layout direction, dimension, gap, margin, padding, typography, action label and color. Do not redesign or infer new content. Mark every mapped DSL node with data-uniui-node equal to its exact id and data-uniui-kind equal to its kind; mark each component frame with data-uniui-group equal to its group id. These attributes are execution traces, not visible text.
Numeric dimensions are CSS pixels and dimensions use border-box. Containers row/column/button map to flex layouts; text uses white-space:pre-wrap and flex-shrink:1; other elements default to flex-shrink:0. system/sans-serif/serif/monospace map to CSS fonts. Text input placeholder and value are distinct. Inputs/buttons reset margin and padding to0 and inherit font/color with transparent background unless explicitly styled. Checkbox maps to a static source-state checkbox. Every source frame uses the topology box and offset relative to its parent; absolute positioning is appropriate only where the topology specifies overlays or for the separate source-paint underlay.
The canvas background and optional gradient are specified by the DSL. Place the canvas-paint sidecar UNDER the complete component hierarchy, never over text or controls. A closed record is a bounded background rectangle with its border and fill; otherwise render all planes at their exact boxes. Its source group names are metadata, not visible text. Preserve transparent component frames after the supplied shared paint adaptation. The same sidecar is given to the fixed compiler; it is not additional visual feedback.
Use the exact specified viewport, zero body margin, embedded or inline CSS and local generic fonts. No JavaScript, SVG, images, external resources, embedded assets or web fonts. Return exactly one JSON object with the html field containing the full document. Do not include explanatory prose.
'''


def request(model,item):
    text=PROMPT+'\nEXECUTABLE_DSL='+json.dumps(item['dsl'],ensure_ascii=False,separators=(',',':'))+'\nCANVAS_PAINT='+json.dumps(item['paint'],ensure_ascii=False,separators=(',',':'))
    return dict(model=model,reasoning={'effort':'low'},max_output_tokens=16384,store=False,
                input=[dict(role='user',content=[dict(type='input_text',text=text)])],
                text=dict(format=dict(type='json_schema',name='dsl_model_backend',strict=True,schema=dict(type='object',properties={'html':dict(type='string',minLength=1)},required=['html'],additionalProperties=False)))),[]


def prepare():
    enable_typography()
    assert not OUT.exists();OUT.mkdir();p=read(FULL/'PROTOCOL.json');cases=read(p['sources']);items={m:{} for m in MODELS};files=[FULL/'PROTOCOL.json',Path(__file__).resolve()]
    checks=[]
    for m in MODELS:
        for page in p['pages']:
            f=FULL/m/'full'/f'page-{page}/RESULT.json';r=read(f);files.append(f)
            item=dict(upstream_result=str(f),upstream_status=r['status'])
            if r['status']=='rendered':
                dslfile=Path(r['folder'])/'unified-dsl.json';image,_=load_srgb(Path(cases[page]['entry']['receipt']['reference']),assume_untagged_srgb=True)
                groups=cases[page]['entry']['preflight']['groups'];back=base.surface(image,groups)
                paint=dict(closed=back,planes=[] if back else base.planes(image,groups),surround=base.surround_color(image) if back else None)
                item.update(dsl=read(dslfile),dsl_file=str(dslfile),dsl_sha256=sha(dslfile),paint=paint);files.append(dslfile)
                replay_proof=fixed_replay(cases[page],item,r)
                b,images=request(m,item);assert not images and len(b['input'][0]['content'])==1
                for cap in LADDERS[m]:wire_body(b,cap)
                checks.append(dict(model=m,page=page,zero_images=True,same_final_executable_dsl=True,canvas_paint_preserved=True,fixed_backend_replay=replay_proof))
            items[m][page]=item
    save(OUT/'INPUTS.json',items);save(OUT/'SOURCES.json',{p:c['entry'] for p,c in cases.items()});save(OUT/'OFFLINE_CHECKS.json',dict(status='passed',checks=checks,new_api_calls=0))
    files += [OUT/'INPUTS.json',OUT/'SOURCES.json',OUT/'OFFLINE_CHECKS.json',ROOT/'outputs/html20-ablation-suite-20261110/BACKEND_THIRD_PARTY_GATE_V1.json']
    files += [Path(__file__).with_name(n) for n in ['length_policy_v2.py','length_client_v2.py','length_transport_v1.py','image_only_baseline_v1.py','method_v11.py','method_v6.py','ablation_paths_v2.py']]
    files += [ROOT/'research'/n for n in ['paper_pipeline_html_v1/compiler.py','paper_pipeline_html_v1/matched_ten.py','paper_pipeline_html_v1/landmarks.py','paper_canvas_surface_v1.py','paper_backdrop_planes_v1.py']]
    files += [Path(c['entry']['receipt']['reference']) for c in cases.values()]
    save(OUT/'PROTOCOL.json',dict(status='authorized_prepared',created_utc=datetime.now(timezone.utc).isoformat(),models=MODELS,pages=p['pages'],length_ladders=LADDERS,
        authorization_reference='User requested all required HTML20 controls and ablations. This is the nested deterministic compiler versus MLLM mapping control.',input_bindings={str(f):sha(f) for f in files},
        method='Same final executable DSL and identical canvas paint sidecar as fresh full pipeline; one MLLM whole-HTML mapping call with symmetric length escalation. No source pixels, OCR, source font tables or metric feedback. Mapping errors and failures retained.',
        budget='One additional mapping logical call, up to3 physical transport attempts per output tier. Fixed compiler incurs zero inference calls at this stage; actual overhead reported.',
        scope='T is defined only at D=1. Not a fifth orthogonal factor. This comparison measures backend mapping, not isolated syntax-prompt gains.'))
    print('BACKEND_PREPARED',flush=True)


def fixed_replay(case,item,result):
    """Prove the final IR + same paint suffice to reproduce the fixed backend."""
    ir=item['dsl']
    shallow=dict(schema='uniui-shallow-v2',background=ir['background'],groups=[dict(id=c['id'],component=c['component'],role=c['role'],layout=c['root']['kind']) for c in ir['components']])
    local=dict(locals=[dict(group_id=c['id'],root=c['root']) for c in ir['components']])
    preflight=dict(valid=True,groups=[{k:v for k,v in c.items() if k not in ['root','component','role']} for c in ir['components']],canvas=ir['canvas'],topology=ir['topology'])
    code,_,dsl=compile_html(shallow,local,preflight)
    code,_=lower_landmarks(paint_html(code,item['paint']),dsl)
    original=Path(result['folder'])/'index.html'
    assert code==original.read_text(),'FINAL_IR_PAINT_DO_NOT_REPRODUCE_FIXED_BACKEND'
    return dict(byte_identical_html=True,reconstructed_only_from_final_ir_and_same_paint=True,original_html=str(original),original_html_sha256=sha(original))


def run(pages):
    manifest=OUT/'PROTOCOL.json';p=read(manifest);items=read(OUT/'INPUTS.json');sources=read(OUT/'SOURCES.json');proxy=system_proxy();slots={m:BoundedSemaphore(2) for m in MODELS};stopped={m:Event() for m in MODELS}
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def one(model,page):
            folder=OUT/model/f'page-{page}';folder.mkdir(parents=True,exist_ok=True);result=folder/'RESULT.json'
            if result.exists():return read(result)
            item=items[model][page]
            if item['upstream_status']!='rendered':
                r=dict(status='blocked_upstream_failure',upstream_result=item['upstream_result']);save(result,r);return r
            with slots[model],(folder/'process.lock').open('a') as cell:
                fcntl.flock(cell,fcntl.LOCK_EX|fcntl.LOCK_NB)
                if stopped[model].is_set():return dict(status='blocked',reason='MODEL_PROVIDER_STOP')
                client=Client(folder,model,manifest,proxy)
                try:
                    b,images=request(model,item);text,_=client.call(f'p{page}-dsl-model-backend',b,images);(folder/'response.txt').write_text(text)
                    r=render(folder,decode(text),sources[page],NODE);r.update(dsl_sha256=item['dsl_sha256'],upstream_result=item['upstream_result'])
                    expected=[]
                    def visit(n):
                        expected.append(n['id'])
                        for child in n.get('children',[]):visit(child)
                    for component in item['dsl']['components']:
                        expected.append(component['id']);visit(component['root'])
                    actual=[n['id'] for n in read(folder/'render/GeneratedScreen.json')['diagnostics']['dslGeometry']]
                    from collections import Counter
                    r['mapping_contract']=dict(complete_node_trace=Counter(actual)==Counter(expected),expected_nodes=len(expected),observed_nodes=len(actual),missing=list((Counter(expected)-Counter(actual)).elements()),extra=list((Counter(actual)-Counter(expected)).elements()))
                except Exception as error:
                    r=dict(status='failed',reason=type(error).__name__+':'+str(error))
                    if isinstance(error,StopRun):stopped[model].set()
                finally:client.close()
                save(result,r);print(model,page,'model-backend',r['status'],r.get('ssim'),r.get('reason',''),flush=True);return r
        with ThreadPoolExecutor(max_workers=6) as pool:rows=list(pool.map(lambda t:one(*t),[(m,page) for page in pages for m in MODELS]))
        save(OUT/('PILOT_SUMMARY.json' if len(pages)==3 else 'SUMMARY.json'),dict(rows=rows,stopped_models=[m for m in MODELS if stopped[m].is_set()]))


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('operation',choices=['prepare','run']);a.add_argument('--pages',nargs='+');v=a.parse_args()
    if v.operation=='prepare':prepare()
    else:run(v.pages or read(OUT/'PROTOCOL.json')['pages'])
