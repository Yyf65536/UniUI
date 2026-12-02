"""Versioned local execution isolation; scoring and gates identical to v2.

Only Expo project/port selection changes. Caller verifies dependency bytes,
project files; nonidentical pixels require exact equality of ALL original
diagnostic fields. Original images remain the visual-metric inputs.
Frozen v2 and original trial artifacts remain unchanged.
"""
import os,subprocess
from pathlib import Path
from PIL import Image, ImageChops
from viewport_v4.common import ROOT,NODE,read,save,sha,now
from .common_geometry import evaluate as geometry
from .landmarks import evaluate as anchors
from .replay import OUT


def evaluate(source,dest,entry,gold,execution_review,previous_image=None, *, expo_dir, port):
    expo_dir=Path(expo_dir).resolve()
    assert expo_dir != (ROOT/"renderers/expo-runner").resolve()
    assert port != 8093 and 1024 <= port <= 65535
    source=Path(source);dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    frozen=sha(source)
    review=read(execution_review)
    assert review['source_sha256']==frozen and review['execution_review_passed'] is True
    save(dest/'EXECUTION_REVIEW.json',review)
    save(dest/'EVALUATOR_BINDING.json',{'implementation':str(Path(__file__).resolve()),'sha256':sha(__file__),
        'method_constraints_unchanged':True,'nonconformance_does_not_prevent_measurement':True})
    save(dest/'PREFLIGHT.json',entry['preflight'])
    save(dest/'SOURCE_BINDING.json',{'source':str(source),'sha256':frozen,'created':now(),
        'new_api_calls':0,'same_for_direct_and_DSL':True,'no_generated_DSL_for_direct':True})
    for tool,output in [('rn_inventory.cjs','INVENTORY.json'),('rn_admissibility.cjs','ADMISSIBILITY.json')]:
        args=[NODE,str(ROOT/'research/viewport_v8'/tool),str(source)]
        if tool=='rn_admissibility.cjs':args.append(str(dest/'PREFLIGHT.json'))
        subprocess.run(args+[str(dest/output)],cwd=ROOT,check=True)
    inventory=read(dest/'INVENTORY.json');admissibility=read(dest/'ADMISSIBILITY.json')
    # All original admissibility issues remain. Review authorizes trying a render,
    # not claiming method conformance or safe arbitrary-code execution.
    w,h=entry['preflight']['canvas'];env=dict(os.environ)
    env['PATH']=str(Path(NODE).parent)+os.pathsep+env.get('PATH','')
    command=[NODE,str(ROOT/'renderers/expo-render-v8-diagnostics.js'),str(source),
        '--expo-dir',str(expo_dir),'--output-dir',str(dest/'render'),
        '--width',str(w),'--height',str(h),'--port',str(port),'--timeout','120000']
    with (dest/'render.log').open('x') as log:
        proc=subprocess.run(command,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=210)
    save(dest/'RENDER.json',{'exit_code':proc.returncode,'command':command,'typecheck_required':True})
    if proc.returncode:
        result={'status':'render_failed','scores':None,'visual_acceptance':None}
    else:
        rendered=read(dest/'render/GeneratedScreen.json')
        geo=geometry(entry,rendered,inventory['expected_ids']);marks=anchors(entry,gold,rendered,inventory)
        save(dest/'GEOMETRY.json',geo);save(dest/'ANCHORS.json',marks)
        result={'status':'measured_pending_visual_review','code_admissible':admissibility['admissible'],
            'typechecked':rendered['typechecked'],'geometry_pass':geo['geometry_pass'],
            'label_passes':marks['label_passes'],'label_n':marks['label_denominator'],
            'control_passes':marks['control_passes'],'control_n':marks['control_denominator'],
            'anchor_gate_pass':marks['anchor_gate_pass'],'visual_acceptance':None,
            'first_generation_inferred':False,'new_api_calls':0}
        if previous_image:
            a=Image.open(previous_image).convert('RGB');b=Image.open(dest/'render/GeneratedScreen.png').convert('RGB')
            same=a.size==b.size and ImageChops.difference(a,b).getbbox() is None
            save(dest/'PIXEL_PARITY.json',{'previous':str(previous_image),'same_rgb_pixels':same})
            if not same:
                # Never substitute this new image for the original scored image.
                # Exact equality of ALL old diagnostic fields proves the
                # measured geometry/text/styles are unchanged; extra controls
                # are new evidence, not previously observed behavior.
                old_capture=read(Path(previous_image).with_suffix('.json'))
                checks={k:rendered['diagnostics'].get(k)==v for k,v in old_capture['diagnostics'].items()}
                assert checks and all(checks.values()), 'DIAGNOSTIC_CAPTURE_CHANGED_LAYOUT_OR_TEXT'
                assert old_capture['browserVersion']==rendered['browserVersion']
                assert old_capture['typechecked'] and not old_capture['pageErrors']
                result.update(same_rgb_pixels=False, quality_metrics_use_original_image_only=True,
                    diagnostic_equivalence_receipt=str(dest/'DIAGNOSTIC_EQUIVALENCE.json'))
                save(dest/'DIAGNOSTIC_EQUIVALENCE.json',{
                    'previous_capture':str(Path(previous_image).with_suffix('.json')),
                    'previous_capture_sha256':sha(Path(previous_image).with_suffix('.json')),
                    'new_capture_sha256':sha(dest/'render/GeneratedScreen.json'),
                    'all_original_diagnostic_fields_equal':checks,
                    'same_rgb_pixels':False,'quality_metrics_use_original_image_only':True,
                    'geometry_source_anchor_acceptance_thresholds_unchanged':True})
    assert sha(source)==frozen;result['source_unchanged']=True
    result['code_admissible']=admissibility['admissible']
    result['admissibility_issues']=admissibility.get('issues',[])
    result['method_conformance_independent_of_render_availability']=True
    save(dest/'RESULT.json',result);return result

