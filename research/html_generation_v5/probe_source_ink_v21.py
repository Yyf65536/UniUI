"""Offline input symmetry, unchanged contract and shared backend proof."""
from copy import deepcopy
from pathlib import Path
import base64, json, subprocess, sys
from viewport_v4.common import ROOT, read, save, sha
from .method_v11 import build as old_build
from .method_v21 import build, decode, enable_typography
from paper_pipeline_html_v1.compiler import compile_html
from .compiler_native_v2 import compile_rn


def main(node):
    out=ROOT/'outputs/html-v21-source-ink-compatibility-20261110';out.mkdir(exist_ok=False)
    inputs=ROOT/'outputs/html20-v21-inputs-20261110'
    old=read(ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence/SOURCES.json')
    cases=read(inputs/'generation-evidence/SOURCES.json')
    bindings=read(inputs/'generation-evidence/BINDINGS.json')
    assert all(sha(f)==h for f,h in bindings.items())
    assert list(cases)==list(old)
    enable_typography(); request_checks=[]; compile_checks=[]
    for page,case in cases.items():
        oldcase=deepcopy(case)
        for ledger in oldcase['ledger'].values():ledger.pop('source_glyph_ink',None)
        assert oldcase==old[page], 'ONLY_ADDITIVE_SOURCE_MEASUREMENTS_ALLOWED'
        for group in case['entry']['preflight']['groups']:
            bodies=[]
            for arm in ('dsl','html'):
                a,ab,ash=old_build('gpt-5.6-luna',old[page],group,arm)
                b,bb,bsh=build('gpt-5.6-luna',case,group,arm)
                assert a['text']==b['text'] and ab==bb and ash==bsh
                for k in ('model','reasoning','max_output_tokens','store'):assert a[k]==b[k]
                sa=json.loads(a['input'][0]['content'][0]['text'].split('SHARED_SOURCE_EVIDENCE=',1)[1])
                sb=json.loads(b['input'][0]['content'][0]['text'].split('SHARED_SOURCE_EVIDENCE=',1)[1])
                sb0=deepcopy(sb);sb0['layout_ledger'].pop('source_glyph_ink',None)
                assert sa==sb0
                assert a['input'][0]['content'][1:]==b['input'][0]['content'][1:]
                bodies.append(sb)
            assert bodies[0]==bodies[1], 'EVIDENCE_MUST_BE_IDENTICAL_BETWEEN_ARMS'
            request_checks.append(dict(page=page,group=group['id'],equal_evidence=True,
                schema_unchanged=True,images_unchanged=True))
    historical=ROOT/'outputs/html20-v11-matched-20261110'
    for model in read(historical/'PROTOCOL.json')['models']:
        for page,case in cases.items():
            files=[historical/model/'groups'/page/'dsl'/g['id']/'FIRST.json' for g in case['entry']['preflight']['groups']]
            local=dict(locals=[v for f in files for v in read(f)['canonical']['locals']])
            sh=read(case['shallow']);pre=case['entry']['preflight']
            html,_,dsl=compile_html(sh,local,pre);rn,_=compile_rn(dsl)
            # The per-page local contract remains executable under the new
            # source evidence, and the backend emits the same full tree.
            first=read(files[0]);g=pre['groups'][0]
            body,_,single=build(model,case,g,'dsl')
            decoded,proof=decode(json.dumps(first['payload']),body,case,g,single,'dsl')
            assert decoded==first['canonical'],proof
            h2,_,d2=compile_html(sh,local,pre);r2,_=compile_rn(d2)
            assert html==h2 and rn==r2 and dsl==d2
            compile_checks.append(dict(model=model,page=page,html_and_rn_bytes_unchanged=True,
                html_sha256=__import__('hashlib').sha256(html.encode()).hexdigest(),
                rn_sha256=__import__('hashlib').sha256(rn.encode()).hexdigest()))
            bindings.update({str(f):sha(f) for f in files})
            if model=='gpt-5.6-luna' and page=='1492':
                (out/'GeneratedScreen.tsx').write_text(rn)
    subprocess.run([node,str(ROOT/'research/viewport_v8/rn_typecheck_readonly.cjs'),str(out/'GeneratedScreen.tsx'),str(out/'TYPECHECK.json')],check=True,capture_output=True)
    assert read(out/'TYPECHECK.json')['typecheck_pass']
    for page in ('1492','1963','2818'):
        case=cases[page];w,h=case['entry']['receipt']['canvas']
        source=Path(case['entry']['receipt']['reference'])
        rectangles=[]
        for gid,ledger in case['ledger'].items():
            for row in ledger.get('source_glyph_ink',{}).get('rows',[]):
                x,y,right,bottom=row['ink_xyxy']
                assert 0<=x<right<=w and 0<=y<bottom<=h
                rectangles.append(f'<div title="{gid}:{row["ocr_id"]}" style="position:absolute;left:{x}px;top:{y}px;width:{right-x}px;height:{bottom-y}px;outline:1px solid #ff1493;pointer-events:none"></div>')
        (out/f'{page}.html').write_text(f'<!doctype html><meta charset="utf-8"><style>body{{margin:0}}main{{position:relative;width:{w}px;height:{h}px}}img{{display:block;width:{w}px;height:{h}px}}</style><main><img src="data:image/png;base64,{base64.b64encode(source.read_bytes()).decode()}">'+''.join(rectangles)+'</main>')
    checker=Path(__file__).with_name('check_source_ink_v21.cjs')
    subprocess.run([node,str(checker),str(out)],check=True)
    for f in (Path(__file__).resolve(),checker,Path(__file__).with_name('method_v21.py'),inputs/'READY.json',out/'TYPECHECK.json',out/'BROWSER.json'):
        bindings[str(f)]=sha(f)
    save(out/'RESULT.json',dict(status='passed',new_api_calls=0,
        source_only=True,font_classifier=False,requests=request_checks,
        historical_compiles=compile_checks,native_typecheck=True,
        measured_source_rows=read(inputs/'READY.json')['accepted_ink_rows'],
        limitations='Input extension only. Native typecheck is not native visual fidelity. No evidence of improved model output until a fresh frozen paired pilot.',bindings=bindings))
    print(dict(status='passed',groups=len(request_checks),historical_pages=len(compile_checks),new_api_calls=0))


if __name__=='__main__':main(sys.argv[1])
