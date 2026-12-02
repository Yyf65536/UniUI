"""One RN evaluation path for direct code and DSL compiler artifacts."""
import os,subprocess
from pathlib import Path
from PIL import Image, ImageChops
from viewport_v4.common import ROOT,NODE,read,save,sha,now
from .common_geometry import evaluate as geometry
from .landmarks import evaluate as anchors
from .replay import OUT


def evaluate(source,dest,entry,gold,previous_image=None):
    source=Path(source);dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    frozen=sha(source);save(dest/'PREFLIGHT.json',entry['preflight'])
    save(dest/'SOURCE_BINDING.json',{'source':str(source),'sha256':frozen,'created':now(),
        'new_api_calls':0,'same_for_direct_and_DSL':True,'no_generated_DSL_for_direct':True})
    for tool,output in [('rn_inventory.cjs','INVENTORY.json'),('rn_admissibility.cjs','ADMISSIBILITY.json')]:
        args=[NODE,str(ROOT/'research/viewport_v8'/tool),str(source)]
        if tool=='rn_admissibility.cjs':args.append(str(dest/'PREFLIGHT.json'))
        subprocess.run(args+[str(dest/output)],cwd=ROOT,check=True)
    inventory=read(dest/'INVENTORY.json');admissibility=read(dest/'ADMISSIBILITY.json')
    # This check is a measurement contract, not a security sandbox.
    if not admissibility['admissible']:
        result={'status':'code_contract_unverified','admissibility':admissibility,
            'scores':None,'visual_acceptance':None,'source_unchanged':sha(source)==frozen}
        save(dest/'RESULT.json',result);return result
    w,h=entry['preflight']['canvas'];env=dict(os.environ)
    env['PATH']=str(Path(NODE).parent)+os.pathsep+env.get('PATH','')
    command=[NODE,str(ROOT/'renderers/expo-render-v8-diagnostics.js'),str(source),
        '--expo-dir',str(ROOT/'renderers/expo-runner'),'--output-dir',str(dest/'render'),
        '--width',str(w),'--height',str(h),'--port','8093','--timeout','120000']
    with (dest/'render.log').open('x') as log:
        proc=subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=210)
    save(dest/'RENDER.json',{'exit_code':proc.returncode,'command':command,'typecheck_required':True})
    if proc.returncode:
        result={'status':'render_failed','scores':None,'visual_acceptance':None}
    else:
        rendered=read(dest/'render/GeneratedScreen.json')
        geo=geometry(entry,rendered,inventory['expected_ids']);marks=anchors(entry,gold,rendered,inventory)
        save(dest/'GEOMETRY.json',geo);save(dest/'ANCHORS.json',marks)
        result={'status':'measured_pending_visual_review','code_admissible':True,
            'typechecked':rendered['typechecked'],'geometry_pass':geo['geometry_pass'],
            'label_passes':marks['label_passes'],'label_n':marks['label_denominator'],
            'control_passes':marks['control_passes'],'control_n':marks['control_denominator'],
            'anchor_gate_pass':marks['anchor_gate_pass'],'visual_acceptance':None,
            'first_generation_inferred':False,'new_api_calls':0}
        if previous_image:
            a=Image.open(previous_image).convert('RGB');b=Image.open(dest/'render/GeneratedScreen.png').convert('RGB')
            same=a.size==b.size and ImageChops.difference(a,b).getbbox() is None
            save(dest/'PIXEL_PARITY.json',{'previous':str(previous_image),'same_rgb_pixels':same})
            assert same,'DIAGNOSTIC_CAPTURE_CHANGED_PIXELS'
    assert sha(source)==frozen;result['source_unchanged']=True
    save(dest/'RESULT.json',result);return result


if __name__=='__main__':
    import sys
    page,source,dest=sys.argv[1:]
    entries=read(OUT/'SOURCES.revision2.json');gold=read(OUT/'SOURCE_GOLD.v2.json')
    print(evaluate(source,dest,entries[page],gold['pages'][page],Path(source).parent/'render/GeneratedScreen.png'),flush=True)
