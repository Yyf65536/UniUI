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
OUT=ROOT/'outputs/uniform-viewport20-3model-20261103'
OLD=ROOT/'outputs/app-content-dsl-smoke-20261103'
GROUP=OUT/'guigroup'
GUI=ROOT.parent/'GUIGroup'
MODELS=['glm-5.3-flash','deepseek-v4.1-flash','gpt-5.6-terra']
NODE='$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node'


def read(path):return json.loads(Path(path).read_text())


def check_bindings():
    p=read(OUT/'PROTOCOL.json')
    if (OUT/'UPSTREAM_FREEZE.json').exists():
        for f,h in read(OUT/'UPSTREAM_FREEZE.json')['bindings'].items():
            if sha(f)!=h:raise RuntimeError('UPSTREAM_DRIFT:'+f)
    for name,h in p['implementation_bindings'].items():
        if sha(name)!=h:raise RuntimeError('PILOT_IMPLEMENTATION_DRIFT:'+name)
    for name,h in p.get('upstream_bindings',{}).items():
        if sha(name)!=h:raise RuntimeError('UPSTREAM_DRIFT:'+name)
    for r in read(OUT/'CROP_MANIFEST.json')['receipts']:
        for name,key in [('source','source_sha256'),('native_content','native_content_sha256'),('reference','reference_sha256')]:
            if sha(r[name])!=r[key]:raise RuntimeError('SOURCE_DRIFT')
    return p


def overlap(a,b):return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))


def synthesize(model):
    from viewport20.client import PilotClient
    check_bindings();mapping=read(OUT/'INPUT_MAPPING.json')
    for input_id,item in mapping.items():
        page=item['page'];r=item['receipt'];out=OUT/model/f'page-{page}'
        if out.exists():raise ValueError('PRESERVE_EXISTING_PAGE_OUTPUT')
        out.mkdir(parents=True);start=time.perf_counter()
        try:
            groups=groups_native(read(GROUP/'gpt-6.1-sol'/f'page-{input_id}'/'final'/f'{input_id}.json'),r['native_content_size'],r['canvas'])
            from viewport_v2.regions import layout_regions,ocr_ownership
            save(out/'core-groups.json',groups)
            groups=layout_regions(groups,r['native_content_size'],r['canvas'])
            save(out/'groups.json',groups)
            raw_ocr=read(GROUP/'detection/ocr'/f'{input_id}.json')['texts']
            save(out/'OCR_OWNERSHIP.json',ocr_ownership(raw_ocr,groups))
            uied=read(GROUP/'detection/uied'/f'{input_id}.json')['compos']
        except Exception as exc:
            save(out/'GENERATION.json',{'status':'failed','page':page,'model':model,'error':str(exc),'stage':'upstream_or_layout_domain'})
            continue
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
            prompt=SPEC+'\nFor icon nodes the field is icon, e.g. {"id":"back","kind":"icon","role":"back navigation","icon":"arrow-back"}. Never use name as a node field.'+'\nCanvas '+str(r['canvas'])+'; native-to-canonical scale '+str(r['transform']['scale_xy'])+'. Recover each group independently from its labelled crop; batch serialization does not merge groups. Shallow plan:\n'+json.dumps(shallow,ensure_ascii=False)+'\nEvidence:\n'+json.dumps(evidence,ensure_ascii=False)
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
    if a.action=='init':raise RuntimeError('Use orchestrator initialization')
    lock=OUT/'RUNNING.json'
    with lock.open('x') as f:json.dump({'pid':os.getpid(),'action':a.action,'model':a.model},f)
    try:
        if a.action=='dsl':synthesize(a.model)
        elif a.action=='render':render(a.model)
    finally:lock.unlink()

if __name__=='__main__':main()
