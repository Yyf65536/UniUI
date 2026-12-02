"""Freeze the first50 experiment after source, wire and dual-compiler checks."""
import json,subprocess
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha
from viewport_v4.live import ocr_evidence
from html_generation_v5.ablation_inputs_v1 import enable_typography,build,decode
from html_generation_v5.length_client_v2 import wire_body
from html_generation_v5.length_policy_v2 import LADDERS
from html_generation_v5.image_only_baseline_v1 import request as image_request,PROMPT
from html_generation_v5.raw_perception_baseline_v1 import request as raw_request
from paper_pipeline_html_v1.compiler import compile_html
from html_generation_v5.compiler_v6 import compile_rn
from .prepare import NODE,MODEL
from .source_recovery import OUT


def main():
    cohort=read(OUT/'COHORT.json');cases=read(OUT/'coverage-fonts-v1/generation-evidence/SOURCES.json');raw=read(OUT/'RAW_INPUTS.json')
    enable_typography();checks=[];proofroot=OUT/'offline';proofroot.mkdir(exist_ok=True)
    for page in cohort['pages']:
        case=cases[page];entry=case['entry'];groups=entry['preflight']['groups'];sh=read(case['shallow']);evidence=ocr_evidence(entry);locals_=[]
        ib,ii=image_request(MODEL,Path(entry['receipt']['reference']),entry['receipt']['canvas'])
        rb,ri=raw_request(MODEL,raw[page])
        assert ib['input'][0]['content'][0]['text']==PROMPT+f"Viewport: {entry['receipt']['canvas'][0]} by {entry['receipt']['canvas'][1]} CSS pixels."
        assert len(ii)==len(ri)==1 and ri[0]['sha256']==ii[0]['sha256']==entry['receipt']['reference_sha256']
        assert len(rb['input'][0]['content'])==3 and all('SHARED_SOURCE_EVIDENCE=' not in b.get('text','') for b in rb['input'][0]['content'])
        native=read(raw[page]['ocr_file']);assert raw[page]['ocr_lines']==[{k:r[k] for k in ['id','text','confidence','box']} for r in native['observations']]
        for group in groups:
            body,images,sub=build(MODEL,case,group,'dsl')
            assert len(images)==2
            payload=dict(style={},nodes=[dict(id='content',parent='root',kind='text',role='fixture source content',
                text='\n'.join(r['text'] for r in evidence[group['id']]) or 'Fixture',style=dict(fontSize=12,lineHeight=16,color='#111111'))])
            value,validation=decode(json.dumps(payload),body,case,group,sub,'dsl')
            assert value is not None,(page,group['id'],validation)
            locals_+=value['locals']
        html,proof,dsl=compile_html(sh,dict(locals=locals_),entry['preflight']);rn,nativeproof=compile_rn(dsl)
        assert len(proof['nodes'])==len(nativeproof['node_trace'])
        for b in [ib,rb,body]:
            low,high=wire_body(b,LADDERS[MODEL][0]),wire_body(b,LADDERS[MODEL][-1]);assert low['messages']==high['messages']
        record=dict(page=page,groups=len(groups),fixture_contract_and_both_compilers=True,raw_input_is_original=True,source_sha256=entry['receipt']['reference_sha256'])
        if page in ['2','988','1009']:
            f=proofroot/page;f.mkdir(exist_ok=True);(f/'index.html').write_text(html);(f/'GeneratedScreen.tsx').write_text(rn)
            subprocess.run([NODE,str(ROOT/'renderers/html-layout-render.js'),str(f/'index.html'),str(f/'render'),*map(str,entry['receipt']['canvas'])],check=True,capture_output=True,timeout=120)
            subprocess.run([NODE,str(ROOT/'research/viewport_v8/rn_typecheck_readonly.cjs'),str(f/'GeneratedScreen.tsx'),str(f/'TYPECHECK.json')],check=True,capture_output=True,timeout=120)
            assert read(f/'TYPECHECK.json')['typecheck_pass'];record['fixture_render_and_typecheck']=True
        checks.append(record)
    save(proofroot/'RESULT.json',dict(status='passed',checks=checks,new_api_calls=0,fixture_only_not_reconstruction=True,
        source_coverage_audit=str(OUT/'coverage-v1/AUDIT.json'),source_recovery_audit=str(OUT/'SOURCE_RECOVERY_AUDIT.json')))
    codefiles=list(Path(__file__).parent.glob('*.py'))
    codefiles+=list((ROOT/'research/html_generation_v5').glob('*.py'))
    codefiles+=list((ROOT/'research/paper_pipeline_html_v1').glob('*.py'))
    bindings=read(OUT/'coverage-fonts-v1/generation-evidence/BINDINGS.json')
    for f in codefiles+[OUT/'COHORT.json',OUT/'RAW_INPUTS.json',proofroot/'RESULT.json',OUT/'SOURCE_RECOVERY_AUDIT.json',OUT/'coverage-v1/AUDIT.json']:
        bindings[str(f)]=sha(f)
    for row in cohort['selected']:
        for k in ['source','grouping','original_grouping','uied']:
            f=Path(row[k]);bindings[str(f)]=sha(f)
    n=sum(len(c['entry']['preflight']['groups']) for c in cases.values())
    prior=read(ROOT/'outputs/html20-ablation-g1c1-v2-20261110/PROTOCOL.json')
    protocol=dict(status='authorized_prepared',run_root=str(OUT),models=[MODEL],pages=cohort['pages'],pilot_pages=cohort['pilot_pages'],
        authorization_reference=cohort['authorization'],sources=str(OUT/'coverage-fonts-v1/generation-evidence/SOURCES.json'),raw_inputs=str(OUT/'RAW_INPUTS.json'),
        input_bindings=bindings,release_manifest=prior['release_manifest'],release_sha256=prior['release_sha256'],length_ladders=LADDERS,
        logical_cap=4*n+3*len(cases),physical_cap=3*(4*n+3*len(cases)),
        per_page_downstream_cap={p:2*len(c['entry']['preflight']['groups']) for p,c in cases.items()},
        arms=['image_only','raw_perception','raw_perception_feedback','raw_perception_budget','no_visual_feedback','full'],
        source_preparation='Source-only clean image restoration, overlap normalization and full partition text ownership. Same source pixels/all native OCR shared where the arm permits. No target HTML input.',
        generation='Frozen V11 local DSL prompt/schema/compiler. New shallow plans generated only with DeepSeek. No GPT key read or API call.',
        primary_module_contrast='Full structured synthesis route versus raw OCR/UIED direct code under the frozen downstream2N logical ceiling; no shallow/curated evidence given to direct code. Planning calls and preparation cost separately reported.',
        no_visual_feedback='The identical first structurally accepted local DSL before model visual feedback and deterministic layout repair; mandatory validation remains.',
        controls='Unchanged existing image/raw generation and visual-revision prompts. No tuning, distractors, extra helpful hints, page best-of or degraded controls.',
        transport='Inherited bounded length ladder and at most3 transient physical attempts per tier; structural repair independent; retain unknown fees.',
        pilot_gate='First3 dataset IDs; technical input/contract/accounting and visual review gate, not control-quality selection. No silent sample replacement.',
        old20_read_only=True,selection_scope='Expanded development cohort, seven old20 overlaps; source-dependent fixes already inspected these50. No heldout claim.',
        retained_diagnostics='Old20 factor grid, shared-plan direct code and backend substitution retained as supplemental evidence; not repeated over50.')
    path=OUT/'RUN_PROTOCOL.json'
    if path.exists():assert read(path)==protocol
    else:save(path,protocol)
    print('OFFLINE_PASSED',len(checks),'groups',n,'logical cap',protocol['logical_cap'],flush=True)


if __name__=='__main__':main()
