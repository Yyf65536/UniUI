"""Contract, image-input and dual-backend checks for the frozen interventions."""
from pathlib import Path
import json,subprocess
from viewport_v4.common import ROOT,read,save,sha
from viewport_v4.live import ocr_evidence
from paper_pipeline_html_v1.compiler import compile_html
from .compiler_v6 import compile_rn
from .ablation_inputs_v1 import enable_typography,build,decode
from .length_client_v1 import wire_body
from .length_policy_v1 import LADDERS

NODE='/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node'


def main():
    enable_typography();out=ROOT/'outputs/html20-ablation-offline-v1-20261110';out.mkdir(exist_ok=True);checks=[]
    for g,c in [(0,1),(1,0),(0,0)]:
        run=ROOT/f'outputs/html20-ablation-g{g}c{c}-v1-20261110';protocol=read(run/'PROTOCOL.json');cases=read(protocol['sources'])
        assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
        for page,case in cases.items():
            locals_=[];sh=read(case['shallow']);entry=case['entry'];groups=entry['preflight']['groups'];evidence=ocr_evidence(entry)
            for group in groups:
                reference=None
                for arm in ('dsl','html'):
                    body,images,sub=build('gpt-5.6-luna',case,group,arm)
                    assert len(images)==(1 if not c else 1+(1 if g else len(case['detail_crops'])))
                    info=body['input'][0]['content'][0]['text'].split('SHARED_SOURCE_EVIDENCE=',1)[1]
                    if reference is None:reference=info
                    else:assert reference==info
                    for m in LADDERS:
                        body['model']=m
                        a=wire_body(body,LADDERS[m][0]);b=wire_body(body,LADDERS[m][-1]);key='input' if m.startswith('gpt-') else 'messages'
                        assert a[key]==b[key]
                body,images,sub=build('gpt-5.6-luna',case,group,'dsl')
                text='\n'.join(r['text'] for r in evidence[group['id']]) or 'Fixture'
                payload=dict(style={},nodes=[dict(id='content',parent='root',kind='text',role='fixture content',text=text,style=dict(fontSize=12,lineHeight=16,color='#111111'))])
                canonical,validation=decode(json.dumps(payload),body,case,group,sub,'dsl')
                assert canonical is not None,(g,c,page,group['id'],validation)
                locals_.extend(canonical['locals'])
            html,proof,dsl=compile_html(sh,dict(locals=locals_),entry['preflight']);rn,rnproof=compile_rn(dsl)
            assert len(proof['nodes'])==len(rnproof['node_trace'])
            record=dict(g=g,c=c,page=page,groups=len(groups),strict_decode=True,html_compile=True,rn_compile=True,source_evidence_identical_between_d_and_html=True,source_sha256=entry['receipt']['reference_sha256'])
            if page=='1492':
                folder=out/f'g{g}c{c}';folder.mkdir(exist_ok=True);(folder/'index.html').write_text(html);(folder/'GeneratedScreen.tsx').write_text(rn)
                subprocess.run([NODE,str(ROOT/'renderers/html-layout-render.js'),str(folder/'index.html'),str(folder/'render'),*map(str,entry['receipt']['canvas'])],check=True,capture_output=True,timeout=90)
                subprocess.run([NODE,str(ROOT/'research/viewport_v8/rn_typecheck_readonly.cjs'),str(folder/'GeneratedScreen.tsx'),str(folder/'TYPECHECK.json')],check=True,capture_output=True,timeout=120)
                assert read(folder/'TYPECHECK.json')['typecheck_pass'];record['fixture_html_render_and_rn_typecheck']=True
            checks.append(record)
    save(out/'RESULT.json',dict(status='passed',new_api_calls=0,checks=checks,limitations='Synthetic contract fixtures prove interface/compiler validity, not reconstruction quality or native RN rendering.',bindings={str(Path(__file__).resolve()):sha(Path(__file__).resolve())}))
    print('OFFLINE_PASSED',len(checks),flush=True)


if __name__=='__main__':main()
