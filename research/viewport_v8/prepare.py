"""Prepare fixed historical20 inputs and a within-model study draft, offline."""
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v4.topology import adapt,validate
from .replay import OUT

def main():
    old=ROOT/'outputs/uniform-viewport20-3model-20261103'
    pages=read(old/'COHORT.json')['pages'];mapping=read(old/'INPUT_MAPPING.json')
    previous=read(ROOT/'outputs/viewport-v5-layout-crossmodel-20261105/SOURCES.json')
    pre={r['page']:r for r in read(ROOT/'outputs/viewport-v3-p0-offline-20261104/run-3/PREFLIGHT.json')}
    sources={};rows=[]
    for page in pages:
        key,item=next((k,v) for k,v in mapping.items() if v['page']==page)
        if page in previous:entry=deepcopy(previous[page])
        else:
            review={'source_only':True,'method':'existing generic v4 recursive ownership adapter; unchanged upstream cores',
                'layers':[],'ocr_path':str(old/f'length-continuation-4/guigroup/detection/ocr/{key}.json')}
            entry={'preflight':adapt(pre[page],review),'review':review,'receipt':item['receipt']}
        validate(entry['preflight']['topology'],entry['preflight']['groups'],entry['preflight']['canvas'])
        for field in ['source','native_content','reference']:
            assert sha(entry['receipt'][field])==entry['receipt'][field+'_sha256']
        sources[page]=entry;groups=len(entry['preflight']['groups'])
        rows.append({'page':page,'groups':groups,'shallow_batches':(groups+11)//12,'local_batches':(groups+2)//3,
            'reused_source_version':page in previous,'valid_topology':True,'all_source_hashes_equal':True})
    OUT.mkdir(exist_ok=True)
    save(OUT/'SOURCES.draft.json',sources);save(OUT/'INPUT_AUDIT.json',{'rows':rows,'fixed20':pages,'generated_output_selection':False})
    stages=sum(r['shallow_batches']+r['local_batches'] for r in rows)
    save(OUT/'STUDY_DRAFT.json',{'created':now(),'status':'draft_not_authorized_to_execute_by_this_file',
        'user_authorization':'Continue repair, then bounded controls/ablations on these20; OpenAI permitted; compare arms within each model, not model rankings.',
        'pages':pages,'models':['gpt-5.6-terra','glm-5.3-flash','deepseek-v4.1-flash'],
        'primary_unit':'paired page within a fixed model; report each model separately; no pooled model ranking',
        'arms':[
            {'id':'full','kind':'fresh hierarchical shallow/local DSL; strict validator/compiler; deterministic source orientation and fixed track/spacing repair'},
            {'id':'direct_rn','kind':'fresh whole-page React Native; same canonical screenshot, all group/OCR evidence, assets policy, model and limits',
             'interpretation':'end-to-end process control; different decomposition and actual token/call use, not isolated causal DSL benefit'},
            {'id':'minus_orientation','kind':'replay same accepted full DSL with source-supported orientation repair disabled; keep same track/spacing sequence'},
            {'id':'minus_feedback','kind':'replay same accepted full DSL with orientation retained but track/spacing feedback disabled'},
            {'id':'raw','kind':'same accepted full DSL before all deterministic layout repairs; not a new paid sample'}],
        'structure_adaptation':'Flat parent decoding is an encoding equivalence, not an optional post-hoc repair. Compare flat/nested generation separately in a bounded paired format probe with identical sources/shallow/evidence. Do not call malformed legacy JSON a valid no-adapter ablation.',
        'readiness_before_study':['offline contract and content-preservation regressions pass','new transport has bounded fresh-generation evidence','known grouping/layer limits resolved or explicit unresolved gates retained','common layout/semantic evaluator implemented for RN and DSL','all20 evaluation inputs, code and budget frozen before requests'],
        'first_attempt':'all planned stages accepted on first response; report schema, compile/render, geometry, content and layout separately',
        'planned_initial_calls_per_model':{'full':stages,'direct_rn':20},
        'tentative_call_policy':'first attempts primary; one structural correction at most per failed stage; choose total cap explicitly at freeze, counting every physical retry; no score reroll or length retry',
        'offline_ablations_new_calls':0,
        'metrics':['60 full-cohort model-page cells per arm including generation failures and unrun separately','typed compile/render success','strict ownership and glyph overflow','source text/control coverage','fixed source component centers/edges and reading order','first and final paired page outcomes','successful-set and common-success-set metric means with n','actual physical calls, usage and latency; unknown cost remains unknown'],
        'controls':['same375px source viewports and crops','same source GUIGroup/OCR inputs, borrowed upstream','same artwork identity exemption but retained footprints','fixed20, no selection by scores','no changing thresholds, deleting content, reducing fonts to fit or leaf absolute positioning','development historical pages, not unseen test data'],
        'source_draft_sha256':sha(OUT/'SOURCES.draft.json'),'online_study_started':False})
    save(OUT/'ACTIVE_HANDOFF.json',{'status':'repair_and_offline_validation','created':now(),'pid':None,
        'user_comparison_unit':'within each model against controls and ablations','online_calls':0,
        'source_draft':str(OUT/'SOURCES.draft.json'),'study_draft':str(OUT/'STUDY_DRAFT.json'),
        'open_issues':['DeepSeek page2 badge layout remains too tall','page177 text sizing, folder placement and modal surface/layers','full20 common RN/DSL layout evaluator pending','flat transport first-generation improvement untested'],
        'do_not_start_old_runs':True})
    print('fixed20 topology/hash pass; full initial stages/model',stages)

if __name__=='__main__':main()
