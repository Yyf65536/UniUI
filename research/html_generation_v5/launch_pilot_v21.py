"""Freeze one independent V21 pilot before new calls; never auto-expand."""
from datetime import datetime, timezone
from pathlib import Path
import fcntl
import os
import subprocess
import sys
from viewport_v4.common import ROOT, read, save, sha
from .runner_v21 import prepare


def main(node):
    out = ROOT/'outputs/html20-v21-source-ink-20261110'
    active = Path('$STUDY_ROOT/ui2code paper/审稿修改/HTML20_CONTINUOUS_ACTIVE_20261110.json')
    previous = ROOT/'outputs/html20-v20-surface-20261110/PILOT_FINAL_CLOSURE.json'
    source_review = ROOT/'outputs/html-v21-source-ink-compatibility-20261110/MANUAL_VISUAL_REVIEW.json'
    assert read(source_review)['status'] == 'passed'
    assert all(sha(f) == h for f,h in read(source_review)['bindings'].items())
    design = ROOT/'outputs/html20-v21-inputs-20261110/DESIGN.json'
    closure = read(previous)
    assert closure['status'] == 'closed_not_expanded' and not closure['inflight']
    assert all(sha(f) == h for f, h in closure['bindings'].items())

    def update(**kwargs):
        value = read(active)
        value.update(updated_utc=datetime.now(timezone.utc).isoformat(), **kwargs)
        save(active, value)

    with (ROOT/'outputs/html20-v21-launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prepare(ROOT/'outputs/html20-v21-inputs-20261110', out)
        selector = Path(__file__).with_name('select_pilot_v21.py')
        baseline = ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json'
        helpers = [Path(__file__).with_name(name) for name in (
            'launch_pilot_v21.py', 'finish_pilot_v21.py', 'select_pilot_v21.py',
            'review_v21.py', 'native_check_v21.py', 'provenance_v21.py',
            'gallery_pilot_v21.py', 'check_gallery_pilot_v21.cjs')]
        save(out/'DEVELOPMENT_PLAN.json', dict(
            created_utc=datetime.now(timezone.utc).isoformat(),
            pilot_pages=['1492', '1963', '2818'],
            hypothesis='Conservative source glyph-ink geometry before synthesis helps distinguish painted letter size from padded OCR boxes, improving initial typography and paragraph/column allocation. Both arms receive the same evidence; no font classifier or generated-output rewrite.',
            base='RetainedV11. No V19 inline runs, V20 surface/line-height extension, V13/V14 preview diagnostics, V17 named-font registry or V18 content frame. Source-only ink measurement reuses the conservative V14 guard before first generation.',
            pilot_gate='All45 stage renders. For each model, full ownSSIM and full relativeSSIM versus matchedDirect nondecreased fromV11 on the same3; Luna relative gain>=0.003. Own LPIPS increase<=0.003 and character-F1 loss<=0.003. Additionally generated/pre-fixed-feedback ownSSIM and relativeSSIM must not decrease. All native typechecks and provenance checks pass; inspect representative images before expansion. Relative changes are null when either paired subset is incomplete.',
            baseline=str(baseline), baseline_sha256=sha(baseline),
            selector=str(selector), selector_sha256=sha(selector),
            budgets='Both arms fresh;2 logical outputs/group, each up to3 transient physical attempts. Same source, perceptual evidence, diagnostics and compositor. Luna16K,GLM16K,DeepSeek32K. Structural correction consumes the second logical slot. All failed/unknown-cost attempts counted; no equal realized-token/cost claim.',
            retry_change='Both arms also retry built-in stream deadlines and missing terminal stream events, validated offline. Explicit permission/quota/policy errors are not evaded. No historical failed request is reclassified.',
            full20_gate='Conditional same20 expansion only after pilot acceptance. Full and generated own/relativeSSIM nondecreased fromV11 for each model; Luna full relative gain>=0.003; all300 renders and60 native typechecks; characterF1 loss<=0.003 and LPIPS increase<=0.003. All20 are development, not held-out.',
            research_scope='Shared perception evidence extension with the existing executable DSL and symmetric transport recovery. Whole-pipeline paired comparison; no isolated causal inference or native visual parity claim.',
            prior_results_read_only=True, new_source_pages=0,
            source_design=str(design), source_design_sha256=sha(design),
            source_manual_review=str(source_review), source_manual_review_sha256=sha(source_review),
            previous_closure=str(previous), previous_closure_sha256=sha(previous),
            launcher=str(Path(__file__).resolve()), launcher_sha256=sha(__file__),
            helper_bindings={str(f.resolve()): sha(f) for f in helpers}))
        update(status='v21_matched_pilot_running', candidate='v21_source_glyph_ink_before_generation',
            candidate_run=str(out),
            design='Independent retainedV11 variant: conservative source glyph ink geometry shared by both arms before synthesis. Executable Mobile hierarchy, schema, HTML/RN backends and feedback unchanged; fresh paired Direct.',
            active_processes=[dict(pid=os.getpid(), role='v21_launcher', log='/tmp/html20-v21-pilot.log')],
            previous_candidate_closure=str(previous),
            offline_checks=dict(old_page_html_and_rn_bytes_identical=60, groups_with_equal_shared_evidence=96,
                source_ink_measurements=384, source_ocr_rows=661, schema_and_images_unchanged=True,
                native_fixture_typecheck='passed', source_overlay_browser='passed',
                transport_retry_scenarios=16, new_api_calls=0),
            latest_observation=dict(checked_utc=datetime.now(timezone.utc).isoformat(), physical_started=0,
                completed=0, failed=0, inflight=0, planned_group_arm_states=84),
            current_findings=dict(v20='Closed:45/45 renders,9/9 full and Direct,138 physical calls including1 recovered connection failure. All3 full-vs-Direct SSIM deltas negative; uniform gate failed; no expansion. V11 retained.',
                v21='Source-only measurements and offline symmetry/contract/compilation checks passed; paired3-page pilot frozen before calls.', human_decision_required=False),
            future_retry_note='V21 includes symmetric bounded stream-deadline and incomplete-stream retries; see frozen protocol and mock proofs.',
            next_steps=['Verify V21 real processes, locks and ledger before taking action.',
                'Finish14 metrics, five-stage contrasts, provenance, native typechecks and visual review. Expand same20 only if frozen gate passes; otherwise diagnose and continue a justified candidate.'])
        try:
            subprocess.run([sys.executable, '-m', 'html_generation_v5.runner_v21', str(out), node,
                            '--pages', '1492', '1963', '2818'], check=True, cwd=ROOT)
            update(status='v21_pilot_generation_complete_offline_checks_running')
            subprocess.run([sys.executable, '-m', 'html_generation_v5.finish_pilot_v21', node], check=True, cwd=ROOT)
            update(status='v21_pilot_ready_for_manual_review', active_processes=[],
                next_steps=['Inspect V21 pilot viewer and generated images.',
                    'Apply frozen gate; same20 expansion only after acceptance. Otherwise close evidence and continue the next justified change.'])
        except BaseException as error:
            update(status='v21_local_run_needs_diagnosis', active_processes=[],
                last_error=type(error).__name__+':'+str(error),
                next_steps=['Inspect logs, real processes and terminal ledgers. Use versioned recovery; never mutate frozen producer code or reissue completed calls.'])
            raise


if __name__ == '__main__':
    main(sys.argv[1])
