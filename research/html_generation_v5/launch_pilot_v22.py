"""Freeze one integrated V22 pilot before new calls; never auto-expand."""
from datetime import datetime, timezone
from pathlib import Path
import fcntl
import os
import subprocess
import sys
from viewport_v4.common import ROOT, read, save, sha
from .runner_v22 import prepare


def main(node):
    out = ROOT/'outputs/html20-v22-joint-typography-20261110'
    active = Path('$STUDY_ROOT/ui2code paper/审稿修改/HTML20_CONTINUOUS_ACTIVE_20261110.json')
    previous = ROOT/'outputs/html20-v21-source-ink-20261110/PILOT_FINAL_CLOSURE.json'
    source_review = ROOT/'outputs/html-v22-joint-typography-compatibility-20261110/MANUAL_VISUAL_REVIEW.json'
    assert read(source_review)['status'] == 'passed'
    assert all(sha(f) == h for f,h in read(source_review)['bindings'].items())
    design = ROOT/'outputs/html20-v22-inputs-20261110/DESIGN_PACKED.json'
    assert read(design)['status'] == 'frozen_ready_for_paired_pilot'
    assert all(sha(f) == h for f,h in read(design)['bindings'].items())
    closure = read(previous)
    assert closure['status'] == 'closed_not_expanded' and not closure['inflight']
    assert all(sha(f) == h for f, h in closure['bindings'].items())

    def update(**kwargs):
        value = read(active)
        value.update(updated_utc=datetime.now(timezone.utc).isoformat(), **kwargs)
        save(active, value)

    with (ROOT/'outputs/html20-v22-launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prepare(ROOT/'outputs/html20-v22-inputs-20261110', out)
        selector = Path(__file__).with_name('select_pilot_v22.py')
        baseline = ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json'
        helpers = [Path(__file__).with_name(name) for name in (
            'launch_pilot_v22.py', 'finish_pilot_v22.py', 'select_pilot_v22.py',
            'review_v22.py', 'native_check_v22.py', 'provenance_v22.py',
            'gallery_pilot_v22.py', 'check_gallery_pilot_v22.cjs')]
        save(out/'DEVELOPMENT_PLAN.json', dict(
            created_utc=datetime.now(timezone.utc).isoformat(),
            pilot_pages=['1492', '1963', '2818'],
            hypothesis='Joint measured font advance, glyph height and light weights help allocate paragraphs and columns at generation time. Positive text line boxes retain source-supported tight baselines. Lossless record factoring reduces repeated input labels/cautions; any token, reasoning-length or quality benefit must be measured. Both arms receive identical evidence and decoding guidance.',
            base='RetainedV11 pipeline with V20 standard surface/positive-text-line-box contract, V21 conservative source glyph ink, new100/300 font measurements and glyph height, and lossless perception record tables. No V17 named fonts, V18 content frame or V19 inline runs. No history relabeled or reused as fresh generation.',
            pilot_gate='All45 stage renders. For each model, full ownSSIM and full relativeSSIM versus matchedDirect nondecreased fromV11 on the same3; Luna relative gain>=0.003. Own LPIPS increase<=0.003 and character-F1 loss<=0.003. Additionally generated/pre-fixed-feedback ownSSIM and relativeSSIM must not decrease. All native typechecks and provenance checks pass; inspect representative images before expansion. Relative changes are null when either paired subset is incomplete.',
            baseline=str(baseline), baseline_sha256=sha(baseline),
            selector=str(selector), selector_sha256=sha(selector),
            budgets='Both arms fresh;2 logical outputs/group, each up to3 transient physical attempts. Same source, perceptual evidence, diagnostics and compositor. Luna16K,GLM16K,DeepSeek32K. Structural correction consumes the second logical slot. All failed/unknown-cost attempts counted; no equal realized-token/cost claim.',
            retry_change='Both arms also retry built-in stream deadlines and missing terminal stream events, validated offline. Explicit permission/quota/policy errors are not evaded. No historical failed request is reclassified.',
            full20_gate='Conditional same20 expansion only after pilot acceptance. Full and generated own/relativeSSIM nondecreased fromV11 for each model; Luna full relative gain>=0.003; all300 renders and60 native typechecks; characterF1 loss<=0.003 and LPIPS increase<=0.003. All20 are development, not held-out.',
            research_scope='Integrated generation-stage typography and perception serialization with the executable shared DSL, HTML/RN backends and symmetric transport recovery. Whole-pipeline comparison; not an isolated prompt ablation. No native visual parity claim.',
            prior_results_read_only=True, new_source_pages=0,
            source_design=str(design), source_design_sha256=sha(design),
            source_manual_review=str(source_review), source_manual_review_sha256=sha(source_review),
            previous_closure=str(previous), previous_closure_sha256=sha(previous),
            launcher=str(Path(__file__).resolve()), launcher_sha256=sha(__file__),
            helper_bindings={str(f.resolve()): sha(f) for f in helpers}))
        update(status='v22_matched_pilot_running', candidate='v22_joint_typography_and_lossless_evidence_tables',
            candidate_run=str(out),
            design='Uniform V22: measured light weights and glyph height plus conservative source ink, validated positive-text-line-box/surface contract, lossless shared evidence tables. Executable Mobile hierarchy, HTML/RN backends and feedback retained; fresh paired Direct.',
            active_processes=[dict(pid=os.getpid(), role='v22_launcher', log='/tmp/html20-v22-pilot.log')],
            previous_candidate_closure=str(previous),
            offline_checks=dict(old_page_html_and_rn_bytes_identical=60, historical_record_roundtrips=96, pilot_group_symmetry=14, current_packed_requests=6,
                source_ink_measurements=384, source_ocr_rows=661, font_candidates_per_ocr_row=16, source_values_preserved=True, output_schema_and_images_unchanged=True,
                native_fixture_typecheck='passed', joint_typography_browser='passed', record_table_roundtrip='passed',
                transport_retry_scenarios=16, new_api_calls=0),
            latest_observation=dict(checked_utc=datetime.now(timezone.utc).isoformat(), physical_started=0,
                completed=0, failed=0, inflight=0, planned_group_arm_states=84),
            current_findings=dict(v21='Closed:39/45 renders,7/9 full and9/9 Direct.135 physical calls include2 observed length terminals. Uniform gate failed; V11 retained, no expansion.',
                v22='Joint typography and lossless shared evidence checks passed; new paired3-page pilot frozen before calls. Whole candidate development comparison only.',human_decision_required=False),
            future_retry_note='V22 includes symmetric bounded stream-deadline and incomplete-stream retries; see frozen protocol and mock proofs.',
            next_steps=['Verify V22 real processes, locks and ledger before taking action.',
                'Finish14 metrics, five-stage contrasts, provenance, native typechecks and visual review. Expand same20 only if frozen gate passes; otherwise diagnose and continue a justified candidate.'])
        try:
            subprocess.run([sys.executable, '-m', 'html_generation_v5.runner_v22', str(out), node,
                            '--pages', '1492', '1963', '2818'], check=True, cwd=ROOT)
            update(status='v22_pilot_generation_complete_offline_checks_running')
            subprocess.run([sys.executable, '-m', 'html_generation_v5.finish_pilot_v22', node], check=True, cwd=ROOT)
            update(status='v22_pilot_ready_for_manual_review', active_processes=[],
                next_steps=['Inspect V22 pilot viewer and generated images.',
                    'Apply frozen gate; same20 expansion only after acceptance. Otherwise close evidence and continue the next justified change.'])
        except BaseException as error:
            update(status='v22_local_run_needs_diagnosis', active_processes=[],
                last_error=type(error).__name__+':'+str(error),
                next_steps=['Inspect logs, real processes and terminal ledgers. Use versioned recovery; never mutate frozen producer code or reissue completed calls.'])
            raise


if __name__ == '__main__':
    main(sys.argv[1])
