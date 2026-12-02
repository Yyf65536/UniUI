"""Seal the audited prospective release; no network or paid executor is invoked."""
import importlib.metadata
import json
import platform
import subprocess
import sys
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now,NODE
from . import VERSION
from .policy import MODELS,SHALLOW_BATCH,LOCAL_BATCH,ARMS
from .regression import verify_history,O,OLD


def put(path,value):
    with Path(path).open('x') as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')


def run(destination):
    destination=Path(destination).resolve()
    assert not (destination/'METHOD_FREEZE.json').exists(),'RELEASE_ALREADY_FROZEN'
    regression=read(destination/'regression2/RESULT.json')
    post=read(destination/'postprocess-regression3/RESULT.json')
    tests=read(destination/'TEST_RESULTS.json')
    assert tests['success'] and tests['tests']==238
    assert len(regression['rows'])==100 and regression['saved_responses']==487
    assert len(post['rows'])==100 and sum(r['arms'] for r in post['rows'])==392
    assert len(read(destination/'DIRECT_PROMPT_PARITY.json')['rows'])==100
    assert read(destination/'REPORT_PARITY.json')['checks']==252
    history=verify_history()
    # Explicitly verify nested audit bindings, not just their enclosing receipts.
    nested=[OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json',O/'paper-feedback-v6-within-model54/AUDIT_REPORT.json',
        O/'terra-fixed20-within-model58-http503-recovery1/AUDIT_REPORT.json',
        O/'model-extension59-20261107/gpt-5.6-luna/AUDIT_REPORT.json',
        O/'model-extension59-20261107/gpt-6.1-terra/AUDIT_REPORT.json']
    for audit in nested:
        b=read(audit)['bindings'];assert all(sha(p)==h for p,h in b.items()),str(audit)
        history.append(dict(manifest=str(audit),sha256=sha(audit),bound_files=len(b)))
    put(destination/'HISTORICAL_PRESERVATION.json',history)
    policy=dict(version=VERSION,status='frozen_development_release',created=now(),
        models={m:dict(endpoint=x[0],accepted_reported_names=x[1]) for m,x in MODELS.items()},
        model_specific_method_branches=False,main_models=['gpt-5.6-luna','glm-5.3-flash'],
        additional_transfer_model='deepseek-v4.1-flash',new_paid_scope_authorized=False,new_paid_call_cap=0,
        grouping='Borrowed GUIGroup upstream, reviewed and frozen before downstream generation; not our contribution.',
        source='Source-only viewport/OCR/group/local-coordinate/raster/width evidence; pre-generation bound inputs.',
        new_cohort='Not yet collected. Freeze separately and declare app/source split and exact viewport policy before any calls.',
        generation=dict(producer='producer_v14 + source-width retention on correction + isolated model context',
            shallow_batch=SHALLOW_BATCH,local_batch=LOCAL_BATCH,reasoning='low',max_output_tokens=16384,
            corrections_per_stage=1,duplicate_JSON_keys='reject',wire_schema='owned_root_wire unchanged',
            validator='owned_root_diagnostics_v2 unchanged; added failure_phase only',compiler='viewport_v6.compiler unchanged'),
        adaptation=['source_layout','divider_axis','divider_partition'],
        feedback=['margin_box','wrapping','minimum_tracks','source_gutters','blank_tracks','source_vertical_spacing'],
        feedback_policy='Fixed feedback_v6 order; fresh capture after each changed DSL; no score-selected branch.',
        main_arms=['full','direct_rn','raw'],supplement_arms=['minus_orientation','minus_feedback'],
        arms=list(ARMS),ablation='Post-generation modules removed from the same accepted DSL; not fresh generation.',
        direct='Same source-only evidence and width brackets, direct TSX; JSON-envelope correction only, explicit code review before execution.',
        render='Unchanged isolated RN-web typecheck and capture; geometry/anchors remain diagnostic, not quality filters.',
        metrics='measure_available_v3 unchanged;14 metrics, per-model denominators and per-metric finite paired sets',
        compact_display=['ssim_rgb_fullframe_v1','lpips_alex_v01','text_box_iou_coverage','matched_center_distance_diagonal'],
        invalid_OCR='Preserve raw boxes; five dependent text values null; retain nine image values.',
        retry=dict(sdk=0,connection_physical_attempts_including_history=3,backoff_seconds=[5,15],
            length_retry=False,HTTP503_exception=False,other_provider_errors='stop entire run',score_reroll=False),
        preserved_invariants=['source content','accepted typography','strict schema','source ownership bounds',
            'complete denominators','original protocols and scores','separate model reporting'],
        evidence=dict(saved_response_replay=487,model_pages=100,compiled_pages_identical=98,
            historical_failures_preserved=2,postprocess_arm_DSL_code_parities=392,tests=238,
            local_request_parities=100,direct_request_parities=100,metric_report_parities=252,
            new_api_calls=0,new_renders=0,new_first_generation_success_rate=None),
        not_established=['Fresh unified-prompt success rates','Generalization to new screenshots',
            'Universal benefit for every module/model','Equal-budget or isolated DSL causal gains',
            'All components positioned correctly','Native-device/cross-backend maintainability'])
    put(destination/'METHOD.json',policy)
    runtime={'platform':platform.platform(),'machine':platform.machine(),'offline_python':sys.version,
             'offline_executable':sys.executable,'node':NODE,'node_version':subprocess.check_output([NODE,'--version'],text=True).strip(),
             'environment_roles':{},'note':'Separate generation/render and perceptual-metric environments; no packages installed in this task.'}
    snippet="import sys,json,importlib.metadata as m; names=['openai','httpx2','pillow','jsonschema','numpy','torch','lpips','pytorch-msssim','scikit-image']; d={};\nfor n in names:\n try:d[n]=m.version(n)\n except m.PackageNotFoundError:pass\nprint(json.dumps({'python':sys.version,'packages':d}))"
    for role,env in [('generation','.local/element-eval-venv'),('metrics','.local/perceptual-metrics-venv')]:
        exe=ROOT/env/'bin/python';runtime['environment_roles'][role]=dict(executable=str(exe),
            **json.loads(subprocess.check_output([str(exe),'-c',snippet],text=True)))
    put(destination/'RUNTIME.json',runtime)
    files=list((ROOT/'research/paper_pipeline_v1').glob('*.py'))+[ROOT/'research/paper_pipeline_v1/README.md']
    files+=list((ROOT/'research').glob('viewport_v*/*.py'))+list((ROOT/'research/viewport20').glob('*.py'))
    files+=list((ROOT/'research/app_content_v1').glob('*.py'))+list((ROOT/'research/viewport_v8').glob('*.cjs'))
    files+=list((ROOT/'renderers').glob('*diagnostics*.js'))+list((ROOT/'src/uniui').rglob('*.py'))
    files+=[ROOT/'scripts/local_pilot.py',ROOT/'research/run_blind_eval_twenty.py',ROOT/'.local/evaluation-vision-ocr-v1',
            ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json',Path(NODE),
            ROOT/'tests/test_paper_pipeline_v1.py',destination/'METHOD.json',destination/'RUNTIME.json']
    files+=list((ROOT/'tests').glob('test_viewport_v8*.py'))
    # Dependency snapshots may include unused historical modules. METHOD.json,
    # not file inclusion, declares the active method.
    weights=read(ROOT/'outputs/uniform-viewport20-3model-20261103/PROTOCOL.json')['metric_weight_bindings']
    assert all(sha(p)==h for p,h in weights.items());files += [Path(p) for p in weights]
    iso=O/'offline-divider-axis-19';info=read(iso/'ISOLATION.json');project=Path(info['isolated_project'])
    dep=read(iso/'DEPENDENCY_PARITY.json')['files']
    for rel,digest in {**dep,**info['project_hashes']}.items():
        assert sha(project/rel)==digest,'RENDERER_DEPENDENCY_DRIFT:'+rel
    runtime_bindings={str(project/p):h for p,h in {**dep,**info['project_hashes']}.items()}
    put(destination/'RENDERER_DEPENDENCIES.json',dict(bindings=runtime_bindings))
    files.append(destination/'RENDERER_DEPENDENCIES.json')
    bindings={str(p.resolve()):sha(p) for p in sorted(set(files))}
    # Runtime library files are included directly so a run cannot pass by only
    # verifying the unchanged dependency-manifest text.
    bindings.update(runtime_bindings)
    put(destination/'METHOD_FREEZE.json',dict(version=VERSION,created=now(),bindings=bindings,
        active_method=str(destination/'METHOD.json'),new_dataset_bound=False,new_paid_calls_authorized=False))
    put(destination/'RELEASE_BINDING.json',dict(manifest=str(destination/'METHOD_FREEZE.json'),sha256=sha(destination/'METHOD_FREEZE.json')))
    print(json.dumps(dict(version=VERSION,bound_files=len(bindings),sha256=sha(destination/'METHOD_FREEZE.json'),new_api_calls=0)))


if __name__=='__main__':run(sys.argv[1])
