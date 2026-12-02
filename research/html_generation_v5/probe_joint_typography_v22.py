"""Integrate measured font weights/ink heights with the V20 typed contract."""
from copy import deepcopy
from pathlib import Path
import json,subprocess,sys
from viewport_v4.common import ROOT,read,save,sha
from .method_v20 import build as base_build
from .method_v22 import build,decode,enable_typography
from paper_pipeline_html_v1.compiler import compile_html
from .compiler_native_v2 import compile_rn


def main(node):
    out=ROOT/'outputs/html-v22-joint-typography-compatibility-20261110';out.mkdir(exist_ok=False)
    inputs=ROOT/'outputs/html20-v22-inputs-20261110';cases=read(inputs/'generation-evidence/SOURCES.json')
    old=read(ROOT/'outputs/html20-v21-inputs-20261110/generation-evidence/SOURCES.json')
    bindings=dict(read(inputs/'generation-evidence/BINDINGS.json'))
    proofs=[ROOT/'outputs'/p/'RESULT.json' for p in ['html-v20-surface-compatibility-20261110','html-v20-feedback-compatibility-20261110','html-v20-retry-check-20261110']]
    for p in proofs:
        proof=read(p);assert proof['status']=='passed' and all(sha(f)==h for f,h in proof['bindings'].items());bindings[str(p)]=sha(p)
    assert all(sha(f)==h for f,h in bindings.items())
    # All20 source records: only measured candidate weights/heights are added.
    source_rows=0
    for page,case in cases.items():
        stripped=deepcopy(case)
        for gid,ledger in stripped['ledger'].items():
            for ocrid,rows in ledger['font_hypotheses'].items():
                assert len(rows)==16 and {r[1] for r in rows}=={'100','300','400','600'}
                assert all(len(r)==5 and r[2]>0 and r[3]>0 and r[4]>0 for r in rows)
                ledger['font_hypotheses'][ocrid]=[r[:4] for r in rows if r[1] in ('400','600')];source_rows+=1
        assert stripped==old[page]
    enable_typography();checks=[]
    for page in ('1492','1963','2818'):
        case=cases[page]
        for g in case['entry']['preflight']['groups']:
            ev=[]
            for arm in ('dsl','html'):
                body,images,sh=build('gpt-5.6-luna',case,g,arm)
                oldbody,oldimages,oldsh=base_build('gpt-5.6-luna',old[page],g,arm)
                assert body['text']==oldbody['text'] and images==oldimages and sh==oldsh
                assert body['max_output_tokens']==oldbody['max_output_tokens']
                ev.append(json.loads(body['input'][0]['content'][0]['text'].split('SHARED_SOURCE_EVIDENCE=',1)[1]))
            assert ev[0]==ev[1]
            checks.append(dict(page=page,group=g['id'],equal_perception=True,images_and_contract_unchanged=True))
    historical=ROOT/'outputs/html20-v11-matched-20261110';compiles=[]
    for model in read(historical/'PROTOCOL.json')['models']:
        for page in ('1492','1963','2818'):
            case=cases[page];files=[historical/model/'groups'/page/'dsl'/g['id']/'FIRST.json' for g in case['entry']['preflight']['groups']]
            local=dict(locals=[l for f in files for l in read(f)['canonical']['locals']]);sh=read(case['shallow']);pre=case['entry']['preflight']
            html,_,dsl=compile_html(sh,local,pre);rn,_=compile_rn(dsl)
            assert html and rn
            compiles.append(dict(model=model,page=page,html_and_rn_executable=True));bindings.update({str(f):sha(f) for f in files})
    case=cases['1492'];g=case['entry']['preflight']['groups'][0];body,_,sh=build('gpt-5.6-luna',case,g,'dsl')
    value=dict(style={},nodes=[dict(id='card',parent='root',kind='column',role='typography card',style=dict(width=400,height=180,padding=16,gap=12,borderLeftWidth=2,borderLeftColor='#336699')),
        dict(id='light',parent='card',kind='text',role='light heading',style=dict(fontFamily='system',fontSize=28,fontWeight='100',lineHeight=24,color='#222222'),text='Joint typography evidence'),
        dict(id='body',parent='card',kind='text',role='complete paragraph',style=dict(fontFamily='sans-serif',fontSize=16,fontWeight='300',lineHeight=22,color='#444444'),text='Measured ink height and font advance jointly constrain the initial paragraph layout.')])
    local,validation=decode(json.dumps(value),body,case,g,sh,'dsl');assert local,validation
    pre=deepcopy(case['entry']['preflight']);pre.update(canvas=[460,240],groups=[deepcopy(g)])
    pre['groups'][0].update(box=[0,0,460,240],core_box=[0,0,460,240]);pre['topology']=dict(flow=dict(kind='group',id=g['id'],box=[0,0,460,240],core_box=[0,0,460,240]),layers=[])
    sh=deepcopy(sh);sh['groups'][0]['layout']='column';local['locals'][0]['root'].update(kind='column',style=dict(width=460,height=240,padding=20))
    fixture=out/'fixture';fixture.mkdir();html,_,dsl=compile_html(sh,local,pre);(fixture/'index.html').write_text(html);save(fixture/'unified-dsl.json',dsl)
    rn,native=compile_rn(dsl);(fixture/'GeneratedScreen.tsx').write_text(rn);save(fixture/'NATIVE_PROOF.json',native)
    subprocess.run([node,str(ROOT/'research/viewport_v8/rn_typecheck_readonly.cjs'),str(fixture/'GeneratedScreen.tsx'),str(fixture/'TYPECHECK.json')],check=True,capture_output=True)
    assert read(fixture/'TYPECHECK.json')['typecheck_pass']
    checker=Path(__file__).with_name('check_joint_typography_v22.cjs');subprocess.run([node,str(checker),str(fixture)],check=True)
    for f in [Path(__file__).resolve(),checker,Path(__file__).with_name('method_v22.py'),Path(__file__).with_name('method_v21.py'),inputs/'READY.json']:
        bindings[str(f)]=sha(f)
    save(out/'RESULT.json',dict(status='passed',new_api_calls=0,source_rows=source_rows,full20_input_only_additive=True,
        pilot_group_symmetry=checks,historical_pilot_compiles=compiles,reused_bound_v20_backward_compiles=60,
        native_typecheck=True,fixture_browser=read(fixture/'BROWSER.json'),bindings=bindings,
        limit='Same4 generic font families, explicit V20 contract plus V21 source ink and new light-weight/height measurements. No source font classification, model output rewrite or native visual-parity claim.'))
    print(dict(status='passed',source_rows=source_rows,pilot_groups=len(checks),pilot_compiles=len(compiles),new_api_calls=0))


if __name__=='__main__':main(sys.argv[1])
