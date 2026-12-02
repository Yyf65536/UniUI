"""Freeze one independent V20 pilot before new calls; never auto-expand."""
from datetime import datetime, timezone
from pathlib import Path
import fcntl
import os
import subprocess
import sys
from viewport_v4.common import ROOT, read, save, sha
from .runner_v20 import prepare


def main(node):
    out = ROOT/'outputs/html20-v20-surface-20261110'
    active = Path('$STUDY_ROOT/ui2code paper/审稿修改/HTML20_CONTINUOUS_ACTIVE_20261110.json')
    previous = ROOT/'outputs/html20-v19-inline-20261110/PILOT_FINAL_CLOSURE.json'
    closure = read(previous)
    assert closure['status'] == 'closed_not_expanded' and not closure['inflight']
    assert all(sha(f) == h for f, h in closure['bindings'].items())

    def update(**kwargs):
        value = read(active)
        value.update(updated_utc=datetime.now(timezone.utc).isoformat(), **kwargs)
        save(active, value)

    with (ROOT/'outputs/html20-v20-launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prepare(ROOT/'outputs/html20-v6-inputs-20261110', out)
        selector = Path(__file__).with_name('select_pilot_v20.py')
        baseline = ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json'
        helpers = [Path(__file__).with_name(name) for name in (
            'launch_pilot_v20.py', 'finish_pilot_v20.py', 'select_pilot_v20.py',
            'review_v20.py', 'native_check_v20.py', 'provenance_v20.py',
            'gallery_pilot_v20.py', 'check_gallery_pilot_v20.cjs')]
        save(out/'DEVELOPMENT_PLAN.json', dict(
            created_utc=datetime.now(timezone.utc).isoformat(),
            pilot_pages=['1492', '1963', '2818'],
            hypothesis='Per-side borders/corners and positive tight text line boxes remove observed representational failures while preserving column width, source baselines and executable shared Mobile hierarchy. Original model styles map directly to HTML/RN; no post-render clamping.',
            base='RetainedV11. Independent of failedV19 inline runs; no V13/V14 diagnostic/guard changes, V17 named-font registry or V18 content-frame changes.',
            pilot_gate='All45 stage renders. For each model, full ownSSIM and full relativeSSIM versus matchedDirect nondecreased fromV11 on the same3; Luna relative gain>=0.003. Own LPIPS increase<=0.003 and character-F1 loss<=0.003. Additionally generated/pre-fixed-feedback ownSSIM and relativeSSIM must not decrease. All native typechecks and provenance checks pass; inspect representative images before expansion. Relative changes are null when either paired subset is incomplete.',
            baseline=str(baseline), baseline_sha256=sha(baseline),
            selector=str(selector), selector_sha256=sha(selector),
            budgets='Both arms fresh;2 logical outputs/group, each up to3 transient physical attempts. Same source, perceptual evidence, diagnostics and compositor. Luna16K,GLM16K,DeepSeek32K. Structural correction consumes the second logical slot. All failed/unknown-cost attempts counted; no equal realized-token/cost claim.',
            retry_change='Both arms also retry built-in stream deadlines and missing terminal stream events, validated offline. Explicit permission/quota/policy errors are not evaded. No historical failed request is reclassified.',
            full20_gate='Conditional same20 expansion only after pilot acceptance. Full and generated own/relativeSSIM nondecreased fromV11 for each model; Luna full relative gain>=0.003; all300 renders and60 native typechecks; characterF1 loss<=0.003 and LPIPS increase<=0.003. All20 are development, not held-out.',
            research_scope='Generation contract capability plus symmetric transport recovery. Whole-pipeline paired comparison; no isolated causal inference or native visual parity claim.',
            prior_results_read_only=True, new_source_pages=0,
            previous_closure=str(previous), previous_closure_sha256=sha(previous),
            launcher=str(Path(__file__).resolve()), launcher_sha256=sha(__file__),
            helper_bindings={str(f.resolve()): sha(f) for f in helpers}))
        update(status='v20_matched_pilot_running', candidate='v20_surface_and_text_line_boxes',
            candidate_run=str(out),
            design='Independent retainedV11 variant: ordinary side borders/corners plus source-supported positive text line boxes. Same Mobile typed hierarchy, no V19 runs, fresh paired Direct.',
            active_processes=[dict(pid=os.getpid(), role='v20_launcher', log='/tmp/html20-v20-pilot.log')],
            previous_candidate_closure=str(previous),
            offline_checks=dict(old_page_html_and_rn_bytes_identical=60, strict_invalid_cases=6,
                browser_surface_and_line_box_styles='passed', native_fixture_typecheck='passed',
                full_feedback_preserved_styles='passed', transport_retry_scenarios=16, new_api_calls=0),
            latest_observation=dict(checked_utc=datetime.now(timezone.utc).isoformat(), physical_started=0,
                completed=0, failed=0, inflight=0, planned_group_arm_states=84),
            current_findings=dict(v19='Closed:42/45 renders,8/9 full,9/9 Direct,139 calls. Gate failed; not expanded. UniformV11 retained.',
                v20='Offline checks passed and pilot frozen before calls. Await fresh paired3-page evidence.', human_decision_required=False),
            future_retry_note='V20 includes symmetric bounded stream-deadline and incomplete-stream retries; see frozen protocol and mock proofs.',
            next_steps=['Verify V20 real processes, locks and ledger before taking action.',
                'Finish14 metrics, five-stage contrasts, provenance, native typechecks and visual review. Expand same20 only if frozen gate passes; otherwise diagnose and continue a justified candidate.'])
        try:
            subprocess.run([sys.executable, '-m', 'html_generation_v5.runner_v20', str(out), node,
                            '--pages', '1492', '1963', '2818'], check=True, cwd=ROOT)
            update(status='v20_pilot_generation_complete_offline_checks_running')
            subprocess.run([sys.executable, '-m', 'html_generation_v5.finish_pilot_v20', node], check=True, cwd=ROOT)
            update(status='v20_pilot_ready_for_manual_review', active_processes=[],
                next_steps=['Inspect V20 pilot viewer and generated images.',
                    'Apply frozen gate; same20 expansion only after acceptance. Otherwise close evidence and continue the next justified change.'])
        except BaseException as error:
            update(status='v20_local_run_needs_diagnosis', active_processes=[],
                last_error=type(error).__name__+':'+str(error),
                next_steps=['Inspect logs, real processes and terminal ledgers. Use versioned recovery; never mutate frozen producer code or reissue completed calls.'])
            raise


if __name__ == '__main__':
    main(sys.argv[1])
