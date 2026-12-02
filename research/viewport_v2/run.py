"""One fixed 2-image x 2-model pilot, no historical endpoints or scores."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from PIL import Image
from app_content_v1.content import save,sha
from viewport_v2.dsl import groups_native,validate_shallow,merge,compile_rn,SPEC

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'outputs/uniform-viewport-dsl-v2-20261103'
OLD=ROOT/'outputs/app-content-dsl-smoke-20261103'
GROUP=OUT/'guigroup'
GUI=ROOT.parent/'GUIGroup'
MODELS=['gpt-6.1-sol','gpt-6.1-terra']
NODE='$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node'


def read(path):return json.loads(Path(path).read_text())


def check_bindings():
    p=read(OUT/'PROTOCOL.json')
    for name,h in p['implementation_bindings'].items():
        if sha(name)!=h:raise RuntimeError('PILOT_IMPLEMENTATION_DRIFT:'+name)
    for name,h in p.get('upstream_bindings',{}).items():
        if sha(name)!=h:raise RuntimeError('UPSTREAM_DRIFT:'+name)
    for r in read(OUT/'CROP_MANIFEST.json')['receipts']:
        for name,key in [('source','source_sha256'),('native_content','native_content_sha256'),('reference','reference_sha256')]:
            if sha(r[name])!=r[key]:raise RuntimeError('SOURCE_DRIFT')
    return p


def initialize():
    if (OUT/'PROTOCOL.json').exists():raise ValueError('PROTOCOL_EXISTS')
    from PIL import ImageChops
    mapping={};receipts={r['page']:r for r in read(OUT/'CROP_MANIFEST.json')['receipts']}
    for i,page in enumerate(['4','6'],1):
        r=receipts[page];old=read(OLD/'INPUT_MAPPING.json')[str(i)]['receipt']
        assert ImageChops.difference(Image.open(r['native_content']).convert('RGB'),Image.open(old['native_content']).convert('RGB')).getbbox() is None
        diagnostic=read(OUT/'PREFLIGHT_REUSE_DIAGNOSTIC.json')
        assert all(v['srgb_conversion_pixels_equal'] and v['icc_only_creation_timestamp_difference'] for q in diagnostic['comparisons'] for k,v in q.items() if k in ('native_content','reference'))
        assert ImageChops.difference(Image.open(r['reference']).convert('RGB'),Image.open(old['reference']).convert('RGB')).getbbox() is None
        mapping[str(i)]={'page':page,'receipt':r}
    GROUP.mkdir()
    shutil.copytree(OLD/'guigroup/detection',GROUP/'detection')
    for model in MODELS:
        for i in ['1','2']:
            source=OLD/'guigroup'/model/f'page-{i}'/'final'
            shutil.copytree(source,GROUP/model/f'page-{i}'/'final')
    save(OUT/'INPUT_MAPPING.json',mapping)
    files=list(Path(__file__).parent.glob('*.py'))+[ROOT/'research/app_content_v1/content.py',GUI/'openai_official.py',
       ROOT/'renderers/expo-render.js',ROOT/'src/uniui/element_metrics.py',ROOT/'src/uniui/fullpage_metrics.py',ROOT/'src/uniui/canvas.py',
       OUT/'CROP_MANIFEST.json',OUT/'INPUT_MAPPING.json',OUT/'PREFLIGHT_REUSE_DIAGNOSTIC.json',ROOT/'tests/test_viewport_v2.py']
    upstream=[p for p in GROUP.rglob('*') if p.is_file()]
    oldp=read(OLD/'PROTOCOL.json')
    protected={**oldp['protected_historical_bindings'],**{str(p):sha(p) for p in OLD.rglob('*') if p.is_file()}}
    save(OUT/'PROTOCOL.json',{'schema':'uniform_viewport_hierarchical_dsl_pilot_v2','pages':['4','6'],'models':MODELS,
        'physical_request_cap':16,'sdk_retries':0,'max_repairs_per_shallow_or_local_stage':1,
        'generation_path':'fixed viewport -> reused pixel-identical GUIGroup/UIED -> source-only ownership regions -> fresh shallow/local DSL -> strict composition -> deterministic hierarchy-preserving RN compiler',
        'test_policy':'No score-driven repair or endpoint selection. Original grouping costs reported separately; fresh DSL calls only. Two historical development sources, no Direct or held-out claim.',
        'crop_policy':'all381 resolution-based; application text/art may be truncated; no per-image exceptions; not OS-only segmentation',
        'implementation_bindings':{str(p):sha(p) for p in files},'upstream_bindings':{str(p):sha(p) for p in upstream},
        'protected_historical_bindings':protected,'metric_weight_bindings':oldp['metric_weight_bindings'],
        'upstream_reuse':{'pilot':str(OLD),'grouping_calls':8,'pixels_identical':True,'encoded_hashes_bound_separately':True,'ICC_timestamp_difference_proved':True},
        'scope_limits':['row/column ownership bands only; arbitrary overlaps unsupported','source measured vertical bands are not general responsive layout','no image/art asset primitive yet','RN Web only; no business behavior or learned repeated-family reuse proof']})


def overlap(a,b):return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))


def synthesize(model):
    from viewport_v2.client import PilotClient
    check_bindings();mapping=read(OUT/'INPUT_MAPPING.json')
    for input_id,item in mapping.items():
        page=item['page'];r=item['receipt'];out=OUT/model/f'page-{page}'
        if out.exists():raise ValueError('PRESERVE_EXISTING_PAGE_OUTPUT')
        out.mkdir(parents=True);start=time.perf_counter()
        groups=groups_native(read(GROUP/model/f'page-{input_id}'/'final'/f'{input_id}.json'),r['native_content_size'],r['canvas'])
        from viewport_v2.regions import layout_regions,ocr_ownership
        save(out/'core-groups.json',groups)
        groups=layout_regions(groups,r['native_content_size'],r['canvas'])
        save(out/'groups.json',groups)
        raw_ocr=read(GROUP/'detection/ocr'/f'{input_id}.json')['texts']
        save(out/'OCR_OWNERSHIP.json',ocr_ownership(raw_ocr,groups))
        uied=read(GROUP/'detection/uied'/f'{input_id}.json')['compos']
        client=PilotClient(model,out/'calls',GROUP)
        def call_validated(stage,images,prompt,validator):
            last=None
            for attempt in range(2):
                client.stage=f'{page}-{stage}-{attempt+1}'
                text,_=client.generate_many(images,prompt if attempt==0 else prompt+'\nPrevious invalid JSON:\n'+last+'\nValidator errors: '+error+'\nReturn the complete corrected JSON; preserve source content.')
                (out/f'{stage}-{attempt+1}.txt').write_text(text)
                try:value=json.loads(text);result=validator(value)
                except (ValueError,KeyError,TypeError) as exc:
                    error=str(exc);last=text;save(out/f'{stage}-{attempt+1}-rejected.json',{'error':error,'response_preserved':True})
                    if attempt==1:raise
                else:
                    save(out/f'{stage}-accepted.json',value);return value,result
        try:
            shallow_prompt='Construct the semantic shallow DSL for this application screenshot. Return {"schema":"uniui-shallow-v2","background":{"color":"#FFFFFF","gradient":{"colors":["#FFFFFF","#FFFFFF"],"locations":[0,1]}},"groups":[{"id":"g01","component":"MeaningfulPascalCase","role":"semantic responsibility","layout":"column"}]} . Gradient is OPTIONAL and vertical; do not invent it. Exactly preserve every group ID; assign distinct component names. Infer row or column for the internal organization of each group. Do not enumerate leaves. Canonical canvas '+json.dumps(r['canvas'])+'; groups with authoritative ownership regions and preserved original core boxes: '+json.dumps(groups,ensure_ascii=False)
            shallow,_=call_validated('shallow',[('canonical application content',Path(r['reference'])),('native application content',Path(r['native_content']))],shallow_prompt,lambda v:validate_shallow(v,groups))
            evidence=[];images=[('canonical application overview',Path(r['reference']))]
            native=Image.open(r['native_content'])
            for g in groups:
                b=g['native_box'];ib=[max(0,int(b[0])),max(0,int(b[1])),min(native.width,math_ceil(b[2])),min(native.height,math_ceil(b[3]))]
                p=out/'local-crops'/f'{g["id"]}.png';p.parent.mkdir(exist_ok=True);native.crop(ib).save(p)
                texts=[t for t in raw_ocr if overlap(b,[t['column_min'],t['row_min'],t['column_max'],t['row_max']])>0]
                atoms=[]
                for a in uied:
                    q=a['position'];ab=[q['column_min'],q['row_min'],q['column_max'],q['row_max']]
                    area=overlap(ab,b)
                    if area>0:atoms.append({'id':a['id'],'class':a['class'],'box':ab,'fraction':area/((ab[2]-ab[0])*(ab[3]-ab[1])),'warning':'auxiliary; may span multiple groups'})
                evidence.append({'group':g,'crop_native_box':ib,'crop_sha256':sha(p),'raw_ocr':texts,'atoms':atoms})
                images.append((g['id']+' native crop; canonical target box '+str(g['box']),p))
            save(out/'LOCAL_EVIDENCE.json',evidence)
            prompt=SPEC+'\nCanvas '+str(r['canvas'])+'; native-to-canonical scale '+str(r['transform']['scale_xy'])+'. Recover each group independently from its labelled crop; batch serialization does not merge groups. Shallow plan:\n'+json.dumps(shallow,ensure_ascii=False)+'\nEvidence:\n'+json.dumps(evidence,ensure_ascii=False)
            local,dsl=call_validated('local',images,prompt,lambda v:merge(shallow,v,groups,r['canvas']))
            save(out/'unified-dsl.json',dsl);code,proof=compile_rn(dsl)
            (out/'GeneratedScreen.tsx').write_text(code);save(out/'COMPILE_PROOF.json',proof)
            save(out/'GENERATION.json',{'status':'compiled_to_source','page':page,'model':model,'seconds':time.perf_counter()-start,'dsl_sha256':sha(out/'unified-dsl.json'),'code_sha256':sha(out/'GeneratedScreen.tsx'),'source':r['reference']})
            print(model,page,'DSL compiled',flush=True)
        except Exception as exc:
            save(out/'GENERATION.json',{'status':'failed','page':page,'model':model,'error':str(exc),'seconds':time.perf_counter()-start})
            print(model,page,'FAILED',str(exc),flush=True)
            if (GROUP/'STOP.json').exists():raise
        finally:client.close()


def math_ceil(x):
    import math
    return math.ceil(x)


def render(model):
    check_bindings()
    mapping={v['page']:v['receipt'] for v in read(OUT/'INPUT_MAPPING.json').values()}
    for page,r in mapping.items():
        out=OUT/model/f'page-{page}';source=out/'GeneratedScreen.tsx'
        if not source.exists():continue
        if (out/'render').exists():raise RuntimeError('PRESERVE_RENDER')
        env=dict(os.environ);env['PATH']=str(Path(NODE).parent)+os.pathsep+env.get('PATH','')
        command=[NODE,str(ROOT/'renderers/expo-render.js'),str(source),'--expo-dir',str(ROOT/'renderers/expo-runner'),
                 '--output-dir',str(out/'render'),'--width',str(r['canvas'][0]),'--height',str(r['canvas'][1]),'--port','8093','--timeout','120000']
        with (out/'render.log').open('w') as log:result=subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=210)
        save(out/'RENDER.json',{'exit_code':result.returncode,'command':command,'typecheck_required':True})
        print(model,page,'render exit',result.returncode,flush=True)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['init','dsl','render']);ap.add_argument('--model',choices=MODELS);a=ap.parse_args()
    if a.action=='init':initialize();return
    lock=OUT/'RUNNING.json'
    with lock.open('x') as f:json.dump({'pid':os.getpid(),'action':a.action,'model':a.model},f)
    try:
        if a.action=='dsl':synthesize(a.model)
        elif a.action=='render':render(a.model)
    finally:lock.unlink()

if __name__=='__main__':main()
