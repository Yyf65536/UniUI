"""Offline preservation and execution proof for typed surface/text capabilities."""
from copy import deepcopy
from pathlib import Path
import json,subprocess,sys
from viewport_v4.common import ROOT,read,save,sha
from .method_v11 import enable_typography as old_enable,build as old_build
from .method_v20 import enable_typography,build,decode
from paper_pipeline_html_v1.compiler import compile_html
from .compiler_native_v2 import compile_rn


def run(node):
    out=ROOT/'outputs/html-v20-surface-compatibility-20261110';out.mkdir(exist_ok=False)
    cases=read(ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence/SOURCES.json')
    source=ROOT/'outputs/html20-v11-matched-20261110';models=read(source/'PROTOCOL.json')['models']
    old_enable();before=[];bindings={}
    for model in models:
        for page,case in cases.items():
            files=[source/model/'groups'/page/'dsl'/g['id']/'FIRST.json' for g in case['entry']['preflight']['groups']]
            local=dict(locals=[v for f in files for v in read(f)['canonical']['locals']]);sh=read(case['shallow']);pre=case['entry']['preflight']
            html,_,dsl=compile_html(sh,local,pre);rn,_=compile_rn(dsl)
            before.append((model,page,sh,local,pre,html,rn,dsl));bindings.update({str(f):sha(f) for f in files})
    enable_typography();checks=[]
    for model,page,sh,local,pre,html,rn,dsl in before:
        h1,_,d1=compile_html(sh,local,pre);r1,_=compile_rn(d1)
        assert h1==html and r1==rn and d1==dsl,(model,page)
        checks.append(dict(model=model,page=page,html_and_native_code_unchanged=True))
    case=cases['1492'];g=case['entry']['preflight']['groups'][0]
    body,_,sh=build(models[0],case,g,'dsl')
    assert build(models[0],case,g,'html')==old_build(models[0],case,g,'html')
    value=dict(style={},nodes=[dict(id='card',parent='root',kind='column',role='bounded card',style=dict(width=340,height=170,padding=16,gap=16,borderTopWidth=2,borderTopColor='#336699',borderRightWidth=3,borderRightColor='#bb3322',borderLeftWidth=1,borderLeftColor='#116633',borderTopLeftRadius=8,borderBottomRightRadius=12,backgroundColor='#f6f7fa')),
        dict(id='heading',parent='card',kind='text',role='tight heading',style=dict(fontSize=28,lineHeight=24,color='#222222',fontFamily='sans-serif'),text='Tight line box'),
        dict(id='body',parent='card',kind='text',role='body paragraph',style=dict(fontSize=15,lineHeight=22,color='#444444',fontFamily='sans-serif'),text='Per-side borders preserve the content width. Text and surfaces remain shared DSL.')])
    canonical,proof=decode(json.dumps(value),body,case,g,sh,'dsl');assert canonical,proof
    nodes=canonical['locals'][0]['root']['children'];assert nodes[0]['style']==value['nodes'][0]['style']
    assert nodes[0]['children'][0]['style']['lineHeight']==24
    rejected=[]
    for name,mutate in [('zero_line_height',lambda v:v['nodes'][1]['style'].update(lineHeight=0)),
        ('negative_border',lambda v:v['nodes'][0]['style'].update(borderRightWidth=-1)),
        ('invalid_border_color',lambda v:v['nodes'][0]['style'].update(borderRightColor='red')),
        ('negative_margin',lambda v:v['nodes'][0]['style'].update(marginLeft=-1)),
        ('absolute_position',lambda v:v['nodes'][1]['style'].update(position='absolute')),
        ('input_tight_line_height',lambda v:v['nodes'][1].update(kind='input',placeholder='Input',text=None))]:
        bad=deepcopy(value);mutate(bad)
        if name=='input_tight_line_height':bad['nodes'][1].pop('text')
        c,p=decode(json.dumps(bad),body,case,g,sh,'dsl');assert c is None,name
        rejected.append(dict(case=name,issues=p['issues']))
    pre=deepcopy(case['entry']['preflight']);pre.update(canvas=[420,240],groups=[deepcopy(g)])
    pre['groups'][0].update(box=[0,0,420,240],core_box=[0,0,420,240]);pre['topology']=dict(flow=dict(kind='group',id=g['id'],box=[0,0,420,240],core_box=[0,0,420,240]),layers=[])
    sh=deepcopy(sh);sh['groups'][0]['layout']='column';root=canonical['locals'][0]['root'];root['kind']='column';root['style']=dict(width=420,height=240,padding=20)
    fixture=out/'fixture';fixture.mkdir();html,proof,dsl=compile_html(sh,canonical,pre);(fixture/'index.html').write_text(html);save(fixture/'unified-dsl.json',dsl)
    rn,native=compile_rn(dsl);(fixture/'GeneratedScreen.tsx').write_text(rn);save(fixture/'NATIVE_PROOF.json',native)
    subprocess.run([node,str(ROOT/'research/viewport_v8/rn_typecheck_readonly.cjs'),str(fixture/'GeneratedScreen.tsx'),str(fixture/'TYPECHECK.json')],check=True,capture_output=True)
    assert read(fixture/'TYPECHECK.json')['typecheck_pass']
    subprocess.run([node,str(Path(__file__).with_name('check_surface_v20.cjs')),str(fixture)],check=True)
    for f in [Path(__file__),Path(__file__).with_name('check_surface_v20.cjs'),Path(__file__).with_name('surface_contract_v20.py'),Path(__file__).with_name('method_v20.py')]:bindings[str(f.resolve())]=sha(f)
    save(out/'RESULT.json',dict(status='passed',new_api_calls=0,backward_compatible_pages=checks,fixture_browser=read(fixture/'BROWSER.json'),invalid_cases=rejected,native_typecheck=True,
        values_preserved_exactly=True,bindings=bindings,limit='Synthetic HTML render plus RN typecheck; no native-device glyph-layout claim and no fresh model result.'))
    print(dict(status='passed',old_pages=len(checks),invalid_cases=len(rejected)))


if __name__=='__main__':run(sys.argv[1])
