"""Offline text preservation, browser wrapping and shared-backend checks."""
from copy import deepcopy
from pathlib import Path
import json
import subprocess
import sys
from viewport_v4.common import ROOT, read, save, sha
from .method_v11 import enable_typography as old_enable, build as old_build
from paper_pipeline_html_v1.compiler import compile_html as old_html
from .compiler_native_v2 import compile_rn as old_rn
from .compiler_html_v19 import compile_html
from .compiler_native_v19 import compile_rn
from .method_v19 import enable_typography, build, decode
from .rich_text_v19 import inspect_runs, nodes


def run(node):
    out=ROOT/'outputs/html-v19-inline-compatibility-20261110';out.mkdir(exist_ok=False)
    cases=read(ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence/SOURCES.json')
    old=ROOT/'outputs/html20-v11-matched-20261110';models=read(old/'PROTOCOL.json')['models']
    old_enable();checks=[];bindings={}
    # Byte-level code equivalence on every retained full-page canonical tree.
    for model in models:
        for page,case in cases.items():
            groups=case['entry']['preflight']['groups']
            paths=[old/model/'groups'/page/'dsl'/g['id']/'FIRST.json' for g in groups]
            local=dict(locals=[v for f in paths for v in read(f)['canonical']['locals']])
            shallow=read(case['shallow']);pre=case['entry']['preflight']
            before,_,d0=old_html(shallow,local,pre);after,_,d1=compile_html(shallow,local,pre)
            assert before==after and d0==d1,(model,page)
            assert old_rn(d0)[0]==compile_rn(d1)[0],(model,page,'native')
            checks.append(dict(model=model,page=page,html_bytes_identical=True,native_bytes_identical=True))
            bindings.update({str(f):sha(f) for f in paths})
    enable_typography()
    case=cases['1492'];g=case['entry']['preflight']['groups'][0]
    body,_,sh=build(models[0],case,g,'dsl')
    assert build(models[0],case,g,'html')==old_build(models[0],case,g,'html')
    runs=[dict(text='A complete paragraph with ',style={}),
          dict(text='bold red emphasis',style=dict(fontWeight='700',color='#cc2211')),
          dict(text=' and inline_code that continues naturally across the available width. ',style=dict(fontFamily='monospace')),
          dict(text='The final italic sentence stays in the same paragraph.',style=dict(fontStyle='italic'))]
    text=''.join(r['text'] for r in runs)
    value=dict(style={},nodes=[dict(id='paragraph',parent='root',kind='text',role='mixed paragraph',
         style=dict(width=300,fontSize=16,lineHeight=22,color='#222222',fontFamily='sans-serif'),text=text,runs=runs)])
    canonical,validation=decode(json.dumps(value),body,case,g,sh,'dsl');assert canonical,validation
    leaf=next(n for n in nodes(canonical) if n['kind']=='text');assert leaf['runs']==runs
    rejected=[]
    for name,mutate in [
        ('missing_space',lambda v:v['nodes'][0]['runs'][0].update(text='A complete paragraph with')),
        ('run_width',lambda v:v['nodes'][0]['runs'][0]['style'].update(width=50)),
        ('empty_runs',lambda v:v['nodes'][0].update(runs=[])),
        ('run_font_exceeds_line_height',lambda v:v['nodes'][0]['runs'][0]['style'].update(fontSize=80)),
        ('unknown_run_field',lambda v:v['nodes'][0]['runs'][0].update(parent='root')),
        ('missing_parent',lambda v:v['nodes'][0].update(parent='missing'))]:
        bad=deepcopy(value);mutate(bad);c,validation=decode(json.dumps(bad),body,case,g,sh,'dsl');assert c is None,name
        rejected.append(dict(case=name,issues=validation['issues']))
    # Standalone fixture, explicitly not a scored source reconstruction.
    pre=deepcopy(case['entry']['preflight']);pre.update(canvas=[420,240],groups=[deepcopy(g)])
    pre['groups'][0].update(box=[0,0,420,240],core_box=[0,0,420,240])
    pre['topology']=dict(flow=dict(kind='group',id=g['id'],box=[0,0,420,240],core_box=[0,0,420,240]),layers=[])
    sh=deepcopy(sh);sh['groups'][0]['layout']='column'
    root=canonical['locals'][0]['root'];root['kind']='column';root['style']=dict(width=420,height=240,padding=20)
    page,proof,dsl=compile_html(sh,canonical,pre);fixture=out/'fixture';fixture.mkdir()
    (fixture/'index.html').write_text(page);save(fixture/'unified-dsl.json',dsl)
    code,native=compile_rn(dsl);(fixture/'GeneratedScreen.tsx').write_text(code)
    save(fixture/'NATIVE_PROOF.json',native)
    subprocess.run([node,str(ROOT/'research/viewport_v8/rn_typecheck_readonly.cjs'),str(fixture/'GeneratedScreen.tsx'),str(fixture/'TYPECHECK.json')],check=True,capture_output=True)
    assert read(fixture/'TYPECHECK.json')['typecheck_pass']
    subprocess.run([node,str(ROOT/'research/html_generation_v5/check_inline_v19.cjs'),str(fixture)],check=True)
    for f in [Path(__file__),Path(__file__).with_name('check_inline_v19.cjs'),Path(__file__).with_name('rich_text_v19.py'),Path(__file__).with_name('method_v19.py'),Path(__file__).with_name('compiler_html_v19.py'),Path(__file__).with_name('compiler_native_v19.py')]:bindings[str(f.resolve())]=sha(f)
    save(out/'RESULT.json',dict(status='passed',new_api_calls=0,old_full_page_compilers_identical=checks,
        fixture=str(fixture),fixture_browser=read(fixture/'BROWSER.json'),native_typecheck=True,
        invalid_cases_rejected=rejected,bindings=bindings,
        limits='Synthetic inline-flow fixture and backward compatibility, not generation quality or native-device rendering.'))
    print(dict(status='passed',old_pages=len(checks),invalid_cases=len(rejected),new_api_calls=0),flush=True)


if __name__=='__main__':run(sys.argv[1])
