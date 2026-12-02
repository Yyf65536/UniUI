"""Offline preservation and strictness checks for explicit content frames."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
import numpy as np
from PIL import Image
from viewport_v4.common import ROOT, read, save, sha
from paper_pipeline_html_v1.compiler import compile_html
from paper_pipeline_html_v1.generation_v2 import render
from .compiler_native_v17 import compile_rn
from .method_v17 import build as old_build
from .method_v18 import build, decode, enable_typography


def run(node):
    enable_typography()
    source = ROOT/'outputs/html20-v14-ink-20261110'
    inputs = ROOT/'outputs/html20-v17-font-inputs-20261110'
    dest = ROOT/'outputs/html-v18-content-frame-compatibility-20261110'
    dest.mkdir(exist_ok=False)
    cases = read(inputs/'generation-evidence/SOURCES.json')
    models = read(source/'PROTOCOL.json')['models']
    pages = ['1492', '1963', '2818']
    converted = {}; checked = []; bindings = {}
    for model in models:
        for page, case in cases.items():
            for group in case['entry']['preflight']['groups']:
                f = source/model/'groups'/page/'dsl'/group['id']/'FIRST.json'
                previous = read(f); assert previous['status'] == 'accepted'
                root = previous['canonical']['locals'][0]['root']
                value = deepcopy(previous['payload'])
                value.update(layout=root['kind'], style=deepcopy(root['style']))
                body, _, shallow = build(model, case, group, 'dsl')
                canonical, report = decode(json.dumps(value), body, case, group, shallow, 'dsl')
                assert canonical is not None, (model, page, group['id'], report)
                host = canonical['locals'][0]['root']; inner = host['children'][0]
                assert inner['style'] == root['style'] and inner['kind'] == root['kind']
                assert inner['children'] == root['children']
                assert host['style'] == dict(alignItems='flex-start', justifyContent='flex-start',
                                            width=root['style']['width'], height=root['style']['height'])
                assert build(model, case, group, 'html') == old_build(model, case, group, 'html')
                converted[model, page, group['id']] = canonical['locals'][0]
                checked.append(dict(model=model, page=page, group=group['id'], original=str(f)))
                bindings[str(f)] = sha(f)
    def one(args):
        model, page = args; case = cases[page]; entry = case['entry']; pre = entry['preflight']
        shallow = read(case['shallow']); old = []; new = []
        for g in pre['groups']:
            old += read(source/model/'groups'/page/'dsl'/g['id']/'FIRST.json')['canonical']['locals']
            new.append(converted[model, page, g['id']])
        folder = dest/model/page
        images = []
        for label, locals_ in [('old',old),('content_frame',new)]:
            out = folder/label; out.mkdir(parents=True)
            html, proof, dsl = compile_html(shallow, dict(locals=locals_), pre)
            render(out, html, entry, node)
            images.append(out/'render/GeneratedScreen.png')
            save(out/'COMPILE_PROOF.json', proof)
            if label == 'content_frame':
                code, native = compile_rn(dsl); src = out/'GeneratedScreen.tsx'; src.write_text(code)
                save(out/'NATIVE_COMPILE_PROOF.json', native)
                subprocess.run([node,str(ROOT/'research/viewport_v8/rn_typecheck_readonly.cjs'),str(src),str(out/'TYPECHECK.json')], check=True, capture_output=True, timeout=120)
                assert read(out/'TYPECHECK.json')['typecheck_pass']
        a,b = [np.array(Image.open(f).convert('RGBA')) for f in images]
        equal = bool(np.array_equal(a,b))
        return dict(model=model,page=page,pixel_identical=equal,changed_pixels=int(np.any(a!=b,axis=2).sum()),
                    images=[dict(file=str(f),sha256=sha(f)) for f in images],native_typecheck=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        renders = list(pool.map(one,[(m,p) for m in models for p in pages]))
    # A deliberately constructed49px content frame must stay49px under a50px
    # host; this is a contract fixture, not a recovered model result.
    case=cases['1492']; group=case['entry']['preflight']['groups'][0]
    body,_,shallow=build(models[0],case,group,'dsl')
    fixture=dict(layout='column',style=dict(width=1280,height=49,backgroundColor='#212121'),nodes=[dict(id='content_frame',parent='root',kind='separator',role='visible bar',style=dict(width=1280,height=49))])
    canonical,report=decode(json.dumps(fixture),body,case,group,shallow,'dsl');assert canonical
    host=canonical['locals'][0]['root'];inner=host['children'][0]
    assert host['style']['height']==50 and inner['style']['height']==49
    assert report['content_frame_id']=='content_frame_'
    rejected=[]
    for name,mutate in [('conflicting_css_direction',lambda v:v['style'].update(flexDirection='row')),
                        ('missing_content_width',lambda v:v['style'].pop('width')),
                        ('missing_node_style',lambda v:v['nodes'][0].pop('style')),
                        ('negative_margin',lambda v:v['style'].update(marginLeft=-1)),
                        ('undeclared_parent',lambda v:v['nodes'][0].update(parent='missing'))]:
        value=deepcopy(fixture);mutate(value)
        invalid,validation=decode(json.dumps(value),body,case,group,shallow,'dsl');assert invalid is None,name
        rejected.append(dict(case=name,issues=validation['issues']))
    for f in [Path(__file__).resolve(),Path(__file__).with_name('method_v18.py'),Path(__file__).with_name('method_v17.py'),inputs/'generation-evidence/SOURCES.json']:
        bindings[str(f)]=sha(f)
    result=dict(status='passed' if all(r['pixel_identical'] for r in renders) else 'failed',new_api_calls=0,
                canonical_preservation_groups=len(checked),direct_initial_body_identity_groups=len(checked),
                prior_outputs_unchanged=True,renders=renders,strict_rejections=rejected,
                fixture=dict(host_height=50,content_height=49,id_collision_avoided=True),bindings=bindings,
                interpretation='Offline compatibility only. Explicitly wrapped previously valid outputs preserve all styles, text, actions and child order. No failed historical output is relabeled. Pixel equality covers9 selected full-page backend renders; feedback behavior and fresh generation quality remain untested.')
    save(dest/'RESULT.json',result)
    print({k:v for k,v in result.items() if k not in ['bindings','strict_rejections','renders']},flush=True)
    assert result['status']=='passed'


if __name__=='__main__':
    run(sys.argv[1])
