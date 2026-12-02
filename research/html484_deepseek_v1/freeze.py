"""Bind all484 scope, unchanged method, transport proof, and finite paid ceiling."""
from datetime import datetime,timezone
from pathlib import Path
import subprocess
from .common import *


def main():
    cohort=read(OUT/'COHORT.json');proof=OUT/'offline';proof.mkdir(exist_ok=True)
    result=subprocess.run([str(PYTHON),'-m','unittest','html484_deepseek_v1.test_client','-v'],cwd=ROOT,capture_output=True,text=True)
    (proof/'CLIENT_CHECKS.log').write_text(result.stdout+result.stderr);assert result.returncode==0
    save(proof/'CLIENT_CHECKS.json',dict(status='passed',test_count=7,new_api_calls=0,credential_files_read=False))
    scope=dict(status='authoritative_latest_scope',user_instruction='我们这个数据集就只跑html，RN编译兼容问题是不是mobile那边的呢',
        evaluation='HTML only: native screenshot, HTML generation/rendering,14 metrics,2 module ablations plus2 baselines and full.',
        rn_compatibility='Mobile responsibility; no RN compilation fixes or checks and no RN gate in this experiment.',
        shared_method='Keep executable hierarchical DSL, perception/grouping, shallow/local generation, validation/composition, HTML backend and feedback. Sharing method does not require running RN here.',
        supersedes='ANALYSIS50.json.next_scope RN phrase and earlier HTML50 handoff native-style followup. Numerical50 results and historical RN receipts remain unchanged.',
        previous_analysis_sha256=sha(OUT/'ANALYSIS50.json'))
    save_once(OUT/'HTML_ONLY_SCOPE.json',scope)
    old=read(OLD/'EXECUTION_PROTOCOL.json');bindings={f:h for f,h in old['input_bindings'].items() if '/outputs/' not in f}
    assert all(sha(f)==h for f,h in bindings.items()),'OLD_METHOD_CODE_DRIFT'
    for f in list(Path(__file__).parent.glob('*.py'))+[ROOT/'research/html50_deepseek_report_v1.py',proof/'CLIENT_CHECKS.json',OUT/'ANALYSIS50.json',OUT/'HTML_ONLY_SCOPE.json']:
        bindings[str(f)]=sha(f)
    selected={r['page']:r for r in cohort['selected']};n=sum(len(read(selected[p]['grouping'])) for p in cohort['new_pages'])
    plan=dict(status='frozen_before_new_paid_calls',version='html484-v1',models=[MODEL],scope='HTML only',
        authorization='User requests all other metrics and, if results encouraging, entire old dataset on DeepSeek. Latest clarification excludes RN.',
        full_cohort_pages=cohort['pages'],retained_pages=cohort['retained_pages'],fresh_pages=cohort['new_pages'],
        retained_protocol=str(OLD/'EXECUTION_PROTOCOL.json'),retained_protocol_sha256=sha(OLD/'EXECUTION_PROTOCOL.json'),
        main_arms=['image_only','raw_perception','raw_perception_budget','no_visual_feedback','full'],
        ablations={'raw_perception_budget':'Remove entire structured-synthesis module: curated grouping, shallow/local DSL and deterministic DSL compilation. Native OCR/UIED direct code keeps frozen2N feedback ceiling.',
                   'no_visual_feedback':'Identical first accepted DSL before model visual revision and deterministic visual/layout feedback; structural validation remains.'},
        diagnostics_only=['raw_perception_feedback','model_feedback'],model_concurrency=3,logical_cap=4*n+3*len(cohort['new_pages']),physical_cap=3*(4*n+3*len(cohort['new_pages'])),
        budget_interpretation='Conservative global cap from source normalized group count; downstream2N cap unchanged. Shallow planning extra, actual tokens and costs not equated. Length escalation only on observed output-length terminal, unchanged prompt at every tier.',
        method='Reuse original full/controls functions and HTML renderer, compiler, typography, source coverage and feedback. New adapters only for data parsing, bounded transient classifier, failure accounting and finite job orchestration.',
        transport='At most3 physical transient attempts per logical output-length tier; identical wire hash; structural correction separate. Preserve all failures and unknown usage/fees. Refusal closes that task without rephrasing; independent pages continue. Funding, permission, model mismatch or unsupported provider limits stop whole queue.',
        frozen_refusal58='No recovery or new request of historical refused task. Original result retained.',
        retained_serving_abort233='Original failure retained; no hidden retry or replacement. Any future authorized recovery must use a separate receipt and count original physical attempt.',
        adoption='Completed development50 supports expansion; no further quality-based page exclusion or replacement. All484 form fixed denominator. First50 inherited,434 fresh, provenance explicit; no heldout claim.',
        source_contract_policy='Unsupported source inputs remain in denominator and receive failed structured-route receipts; controls still use nativeOCR/UIED. No silent relaxation of DSL schema.',
        metrics='Frozen14 measures, paired common-success means/CIs with explicit n, all planned success denominators; no composite or mixed-model score.7 stage trajectories,5 main configurations.',
        code_bindings=bindings,scope_override=str(OUT/'HTML_ONLY_SCOPE.json'),automations='No automation created or resumed; single finite resumable coordinator.')
    save_once(OUT/'PLAN.json',plan)
    for page in ['58','792']:
        parent=OLD/MODEL/f'page-{page}'/'raw_perception_budget/RESULT.json'
        save_once(OUT/'receipt-overlays'/f'page-{page}'/'raw_perception_feedback/RESULT.json',dict(status='failed' if page=='58' else 'blocked',
            reason='policy_refusal_first_feedback' if page=='58' else 'initial_control_failed',
            historical_result=str(parent),historical_result_sha256=sha(parent),bookkeeping_only=True,new_api_calls=0))
    print('PLAN_FROZEN',484,len(cohort['new_pages']),'logical cap',plan['logical_cap'],flush=True)


if __name__=='__main__':main()
