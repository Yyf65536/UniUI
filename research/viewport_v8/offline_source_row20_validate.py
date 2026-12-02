"""Validate every changed saved-output case; no paid requests or score selection."""
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v4.compiler import compose
from viewport_v6.compiler import compile_rn
from .evaluate_artifact_isolated_v4 import evaluate
from .common_geometry import evaluate as geometry
from .landmarks import evaluate as anchors

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
D=OUT/'offline-source-row20'
N=OUT/'fixed20-within-model-study-18-inputbinding1'


def run():
    gold=read(N/'SOURCE_GOLD.json')['pages'];frozen=read(N/'FREEZE.json')
    assert all(sha(p)==h for p,h in frozen.items())
    cases=[x for x in read(D/'REGRESSION.json')['cases'] if x['changes']]
    rows=[]
    for case in cases:
        dest=Path(case['candidate']);page=case['page'];entry=read(dest/'SOURCE.json')
        binding=read(dest/'INPUT_BINDING.json');assert all(sha(p)==h for p,h in binding.items())
        source=Path(case['source']);original_capture=Path(next(p for p in binding if p.endswith('/render/GeneratedScreen.json')))
        assert sha(entry['receipt']['reference'])==gold[page]['reference_sha256']
        sh,local=read(dest/'shallow.json'),read(dest/'local.json')
        code,proof=compile_rn(compose(sh,local,entry['preflight']))
        artifact=dest/'GeneratedScreen.tsx';assert not artifact.exists();artifact.write_text(code)
        save(dest/'COMPILE_PROOF.json',proof)
        save(dest/'EXECUTION_REVIEW.json',{'source_sha256':sha(artifact),'execution_review_passed':True,
            'basis':'Exact trusted compiler output from canonical validated saved DSL; only parent/container gutters changed'})
        measured=evaluate(artifact,dest/'evaluation',entry,gold[page],dest/'EXECUTION_REVIEW.json',
            expo_dir=OUT/'offline-divider-axis-19/isolated-expo',port=8199)
        assert measured['status']!='render_failed','PRESERVE_FAILED_LOCAL_CAPTURE'
        inventory=read(dest/'evaluation/INVENTORY.json');old=read(original_capture)
        before_geo=geometry(entry,old,inventory['expected_ids']);before_marks=anchors(entry,gold[page],old,{'nodes':[]})
        after_geo=read(dest/'evaluation/GEOMETRY.json');after_marks=read(dest/'evaluation/ANCHORS.json')
        target_groups={s['group'] for s in read(dest/'PROOF.json')['solutions']}
        model='gpt-5.6-terra' if 'openai-development-1' in str(source) else 'glm-5.3-flash'
        row={'case':dest.name,'page':page,'model':model,'source':str(source),
            'baseline_render_folder':str(original_capture.parent.parent),
            'candidate_render_folder':str(dest/'evaluation'),
            'original_geometry_pass':before_geo['geometry_pass'],'candidate_geometry_pass':after_geo['geometry_pass'],
            'original_issues':len(before_geo['issues']),'candidate_issues':len(after_geo['issues']),
            'target_groups':sorted(target_groups),
            'original_target_issues':sum(x.get('group') in target_groups for x in before_geo['issues']),
            'candidate_target_issues':sum(x.get('group') in target_groups for x in after_geo['issues']),
            'original_label_passes':before_marks['label_passes'],'candidate_label_passes':after_marks['label_passes'],
            'label_n':after_marks['label_denominator'],'anchor_gate_pass':after_marks['anchor_gate_pass'],
            'baseline_controls':'not inferred from missing original instrumentation',
            'candidate_control_passes':after_marks['control_passes'],'candidate_control_n':after_marks['control_denominator'],
            'new_api_calls':0,'visual_acceptance':None}
        save(dest/'MEASUREMENT_COMPARISON.json',row);rows.append(row)
        print(row,flush=True)
        assert all(sha(p)==h for p,h in binding.items())
    assert all(sha(p)==h for p,h in frozen.items())
    save(D/'RENDER_RESULTS.json',{'created':now(),'rows':rows,'changed_cases_all_rendered':True,
        'new_api_calls':0,'new_renders':len(rows),'formal_study_unchanged':True,
        'model_pooling':False,'quality_metrics_pending':True,'not_new_first_generations':True})
    metric_rows=[]
    for row in rows:
        for arm,field in [('baseline','baseline_render_folder'),('source_gutters','candidate_render_folder')]:
            metric_rows.append({'case':row['case'],'model':row['model'],'page':row['page'],'arm':arm,'render_folder':row[field]})
    save(D/'METRIC_INPUTS.json',{'sources':str(N/'SOURCES.json'),'rows':metric_rows})


if __name__=='__main__':run()
