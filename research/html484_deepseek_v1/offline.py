"""HTML-only source/wire/DSL compiler verification and immutable batch binding."""
import json,subprocess
from pathlib import Path
from viewport_v4.live import ocr_evidence
from html_generation_v5.ablation_inputs_v1 import enable_typography,build,decode
from html_generation_v5.length_client_v2 import wire_body
from html_generation_v5.length_policy_v2 import LADDERS
from html_generation_v5.image_only_baseline_v1 import request as image_request,PROMPT
from html_generation_v5.raw_perception_baseline_v1 import request as raw_request
from paper_pipeline_html_v1.compiler import compile_html
from .common import *


def freeze(index):
    dest=OUT/'batches'/f'{index:03d}';prepared=read(dest/'PREPARED.json');plan=read(OUT/'PLAN.json')
    path=dest/'EXECUTION_PROTOCOL.json'
    if path.exists():
        p=read(path);assert all(sha(f)==h for f,h in p['input_bindings'].items());return path
    for f,h in plan['code_bindings'].items():assert sha(f)==h,('FROZEN_CODE_DRIFT',f)
    cases=read(prepared['sources']);raw=read(prepared['raw_inputs']);enable_typography()
    checks=[];proofroot=dest/'offline';proofroot.mkdir(exist_ok=True)
    allrows={r['page']:r for r in read(OUT/'COHORT.json')['selected']}
    for page in prepared['pages']:
        row=allrows[page];ib,ii=image_request(MODEL,Path(row['source']),row['canvas']);rb,ri=raw_request(MODEL,raw[page])
        assert ib['input'][0]['content'][0]['text']==PROMPT+f"Viewport: {row['canvas'][0]} by {row['canvas'][1]} CSS pixels."
        assert len(ii)==len(ri)==1 and ri[0]['sha256']==ii[0]['sha256']==row['source_sha256']
        assert len(rb['input'][0]['content'])==3 and all('SHARED_SOURCE_EVIDENCE=' not in b.get('text','') for b in rb['input'][0]['content'])
        native=read(raw[page]['ocr_file']);assert raw[page]['ocr_lines']==[{k:r[k] for k in ['id','text','confidence','box']} for r in native['observations']]
        for b in [ib,rb]:assert wire_body(b,LADDERS[MODEL][0])['messages']==wire_body(b,LADDERS[MODEL][-1])['messages']
        record=dict(page=page,raw_original=True,identical_image=True,html_only=True)
        if page not in cases:
            record.update(source_contract_failed=True,not_excluded=True);checks.append(record);continue
        case=cases[page];entry=case['entry'];groups=entry['preflight']['groups'];sh=read(case['shallow']);evidence=ocr_evidence(entry);locals_=[]
        for group in groups:
            body,images,sub=build(MODEL,case,group,'dsl');assert len(images)==2
            payload=dict(style={},nodes=[dict(id='content',parent='root',kind='text',role='fixture source content',
                text='\n'.join(r['text'] for r in evidence[group['id']]) or 'Fixture',style=dict(fontSize=12,lineHeight=16,color='#111111'))])
            value,validation=decode(json.dumps(payload),body,case,group,sub,'dsl');assert value is not None,(page,group['id'],validation)
            locals_+=value['locals']
        html,proof,dsl=compile_html(sh,dict(locals=locals_),entry['preflight'])
        assert '<html' in html.lower();record.update(groups=len(groups),fixture_dsl_and_html_compiler=True)
        if page in prepared['pages'][:3]:
            f=proofroot/page;f.mkdir(exist_ok=True);(f/'index.html').write_text(html)
            subprocess.run([NODE,str(ROOT/'renderers/html-layout-render.js'),str(f/'index.html'),str(f/'render'),*map(str,entry['receipt']['canvas'])],check=True,capture_output=True,timeout=120)
            assert (f/'render/GeneratedScreen.png').exists();record['fixture_html_render']=True
        checks.append(record)
    save(proofroot/'RESULT.json',dict(status='passed',checks=checks,new_api_calls=0,fixture_only_not_reconstruction=True,rn_requested_or_checked=False))
    bindings=dict(plan['code_bindings']);bindings.update(read(Path(prepared['sources']).parent/'BINDINGS.json'))
    for f in [OUT/'PLAN.json',OUT/'COHORT.json',OUT/'HTML_ONLY_SCOPE.json',dest/'PREPARED.json',dest/'RAW_INPUTS.json',dest/'COVERAGE_AUDIT.json',proofroot/'RESULT.json']:
        bindings[str(f)]=sha(f)
    for page in prepared['pages']:
        for f,h in read(dest/'inputs'/page/'PREPARED.json')['bindings'].items():bindings[f]=h
    caps={page:2*len(cases[page]['entry']['preflight']['groups']) if page in cases else 2*len(read(allrows[page]['grouping'])) for page in prepared['pages']}
    prior=read(OLD/'EXECUTION_PROTOCOL.json')
    protocol=dict(status='authorized_prepared_html_only',run_root=str(OUT),models=[MODEL],pages=prepared['pages'],
        sources=prepared['sources'],raw_inputs=prepared['raw_inputs'],input_bindings=bindings,length_ladders=LADDERS,
        release_manifest=prior['release_manifest'],release_sha256=prior['release_sha256'],
        logical_cap=plan['logical_cap'],physical_cap=plan['physical_cap'],per_page_downstream_cap=caps,
        main_arms=plan['main_arms'],scope='HTML only; no RN compilation, native check, or RN gate.',
        unchanged_html_method_and_control_prompts=True,preparation=str(dest/'PREPARED.json'),plan=str(OUT/'PLAN.json'))
    save_once(path,protocol);print('OFFLINE_PASSED',index,len(checks),flush=True);return path
