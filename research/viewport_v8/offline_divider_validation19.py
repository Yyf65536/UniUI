"""Four local captures of two preserved outputs; no API or formal mutation."""
import os
import subprocess
from pathlib import Path
from PIL import Image, ImageChops
from viewport_v4.common import ROOT, NODE, read, save, sha, now
from viewport_v4.compiler import compose
from viewport_v4.contracts import check_local
from viewport_v6.compiler import compile_rn
from .common_geometry import evaluate as geometry
from .landmarks import evaluate as anchors

OUT = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
N = OUT/'fixed20-within-model-study-18-inputbinding1'
DEST = OUT/'offline-divider-axis-19'


def run():
    isolation = read(DEST/'ISOLATION.json')
    project = Path(isolation['isolated_project'])
    assert project != ROOT/'renderers/expo-runner'
    assert not isolation['external_symlinks']
    assert all(sha(project/p) == h for p,h in isolation['project_hashes'].items())
    frozen = read(N/'FREEZE.json')
    assert all(sha(p) == h for p,h in frozen.items())
    output = DEST/'render-validation'
    output.mkdir(exist_ok=False)
    bindings = {str(N/'PROTOCOL.json'): sha(N/'PROTOCOL.json'),
                str(DEST/'REGRESSION.json'): sha(DEST/'REGRESSION.json'),
                str(Path(__file__)): sha(__file__)}
    env = dict(os.environ)
    env['PATH'] = str(Path(NODE).parent)+os.pathsep+env.get('PATH','')
    gold = read(N/'SOURCE_GOLD.json')['pages']
    rows = []
    for page, name in [('327','candidate-4-page327'), ('380','candidate-7-page380')]:
        candidate = DEST/name
        before = read(candidate/'INPUT_BINDING.json')
        assert all(sha(p) == h for p,h in before.items())
        bindings.update(before)
        entry = read(candidate/'SOURCE.json')
        original = N/'glm-5.3-flash/full'/('page-'+page)/'first-renderable'
        states = []
        for arm in ['original','axis_v2']:
            folder = output/('page-'+page)/arm
            folder.mkdir(parents=True,exist_ok=False)
            source = original if arm == 'original' else candidate
            shallow,local = read(source/'shallow.json'),read(source/'local.json')
            assert check_local(local,shallow,entry['preflight']['groups'])['valid']
            unified = compose(shallow,local,entry['preflight'])
            code,proof = compile_rn(unified)
            if arm == 'original':
                assert code == (original/'GeneratedScreen.tsx').read_text(), 'COMPILER_PARITY'
            save(folder/'unified-dsl.json',unified)
            save(folder/'COMPILE_PROOF.json',proof)
            artifact = folder/'GeneratedScreen.tsx'
            artifact.write_text(code)
            for tool,target in [('rn_inventory.cjs','INVENTORY.json'),('rn_admissibility.cjs','ADMISSIBILITY.json')]:
                save(folder/'PREFLIGHT.json',entry['preflight'])
                args = [NODE,str(ROOT/'research/viewport_v8'/tool),str(artifact)]
                if tool == 'rn_admissibility.cjs': args += [str(folder/'PREFLIGHT.json')]
                subprocess.run(args+[str(folder/target)],cwd=ROOT,check=True)
            w,h = entry['preflight']['canvas']
            cmd = [NODE,str(ROOT/'renderers/expo-render-v8-diagnostics.js'),str(artifact),
                '--expo-dir',str(project),'--output-dir',str(folder/'render'),
                '--width',str(w),'--height',str(h),'--port','8199','--timeout','120000']
            with (folder/'render.log').open('x') as log:
                proc = subprocess.run(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=210)
            save(folder/'RENDER.json',{'command':cmd,'exit_code':proc.returncode,'new_api_calls':0})
            assert proc.returncode == 0, 'LOCAL_RENDER_FAILED_PRESERVE_OUTPUT'
            rendered = read(folder/'render/GeneratedScreen.json')
            inventory = read(folder/'INVENTORY.json')
            geo = geometry(entry,rendered,inventory['expected_ids'])
            marks = anchors(entry,gold[page],rendered,inventory)
            save(folder/'GEOMETRY.json',geo)
            save(folder/'ANCHORS.json',marks)
            if arm == 'original':
                a,b = original/'render/GeneratedScreen.png',folder/'render/GeneratedScreen.png'
                ia,ib = Image.open(a).convert('RGB'),Image.open(b).convert('RGB')
                same = ia.size == ib.size and ImageChops.difference(ia,ib).getbbox() is None
                save(folder/'PIXEL_PARITY.json',{'original':str(a),'original_sha256':sha(a),
                    'isolated_sha256':sha(b),'same_rgb_pixels':same})
                assert same, 'ISOLATED_RENDER_PIXEL_MISMATCH'
            state = {'page':page,'arm':arm,'render_folder':str(folder),
                'image_sha256':sha(folder/'render/GeneratedScreen.png'),
                'geometry_pass':geo['geometry_pass'],'issue_n':len(geo['issues']),
                'g08_issues':sum(x.get('group') == 'g08' for x in geo['issues']),
                'label_passes':marks['label_passes'],'label_n':marks['label_denominator'],
                'control_passes':marks['control_passes'],'control_n':marks['control_denominator'],
                'anchor_gate_pass':marks['anchor_gate_pass'],'visual_review':'pending'}
            states.append(state)
            print(state,flush=True)
        rows.extend(states)
        assert all(sha(p) == h for p,h in before.items())
    assert all(sha(p) == h for p,h in frozen.items())
    assert all(sha(p) == h for p,h in bindings.items())
    save(output/'RESULTS.json',{'created':now(),'rows':rows,'bindings':bindings,
        'original_inputs_and_frozen_implementation_unchanged':True,
        'new_api_calls':0,'local_capture_n':4,'baseline_pixel_parity_both_pages':True,
        'formal_results_modified':False,'fonts_styles_content_order_preserved':True,
        'quality_metrics_and_visual_review':'pending','not_new_first_generations':True})


if __name__ == '__main__':
    run()
