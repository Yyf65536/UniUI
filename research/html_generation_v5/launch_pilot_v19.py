"""Freeze and run one fresh matched inline-text pilot, then offline acceptance."""
from datetime import datetime,timezone
from pathlib import Path
import fcntl,os,subprocess,sys
from viewport_v4.common import ROOT,read,save,sha
from .runner_v19 import prepare


def main(node):
    out=ROOT/'outputs/html20-v19-inline-20261110'
    active=Path('$STUDY_ROOT/ui2code paper/审稿修改/HTML20_CONTINUOUS_ACTIVE_20261110.json')
    def update(**kwargs):
        value=read(active);value.update(updated_utc=datetime.now(timezone.utc).isoformat(),**kwargs);save(active,value)
    with (ROOT/'outputs/html20-v19-launch.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        prepare(ROOT/'outputs/html20-v6-inputs-20261110',out)
        selector=Path(__file__).with_name('select_pilot_v19.py')
        save(out/'DEVELOPMENT_PLAN.json',dict(created_utc=datetime.now(timezone.utc).isoformat(),pilot_pages=['1492','1963','2818'],
            hypothesis='Optional typed inline runs preserve whole-paragraph wrapping and mixed typography within the existing Mobile hierarchy; no per-leaf positioning, HTML-first IR export or post-render text rewriting.',
            base='RetainedV11; no V13/V14 diagnostic/guard additions, V17 named-font registry or V18 content-frame changes.',
            pilot_gate='All45 stage renders. For each model, full ownSSIM and full relativeSSIM versus matchedDirect nondecreased fromV11 on the same3; Luna relative gain>=0.003. Own LPIPS increase<=0.003 and character-F1 loss<=0.003. Additionally generated/pre-fixed-feedback ownSSIM and relativeSSIM must not decrease. All native typechecks and provenance checks pass; inspect representative images before expansion.',
            baseline=str(ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json'),
            baseline_sha256=sha(ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json'),
            selector=str(selector),selector_sha256=sha(selector),
            budgets='Both arms fresh;2 logical outputs/group, each up to3 transient physical attempts. Same source, perceptual evidence, diagnostics and compositor. Luna16K,GLM16K,DeepSeek32K. All failures counted; no equal realized-token/cost claim.',
            full20_gate='Conditional same20 expansion only after pilot acceptance. Full and generated own/relativeSSIM nondecreased fromV11 for each model; Luna full relative gain>=0.003; all300 renders and60 native typechecks; characterF1 loss<=0.003 and LPIPS increase<=0.003. All20 are development, not held-out.',
            research_scope='An explicit shared-IR extension plus revised symmetric transport retry policy. No isolated causal inference from the whole-pipeline comparison.',
            prior_results_read_only=True,new_source_pages=0,launcher=str(Path(__file__).resolve()),launcher_sha256=sha(__file__)))
        update(status='v19_matched_pilot_running',candidate_run=str(out),active_processes=[dict(pid=os.getpid(),role='v19_launcher',log='/tmp/html20-v19-pilot.log')])
        try:
            subprocess.run([sys.executable,'-m','html_generation_v5.runner_v19',str(out),node,'--pages','1492','1963','2818'],check=True,cwd=ROOT)
            update(status='v19_pilot_generation_complete_offline_checks_running')
            subprocess.run([sys.executable,'-m','html_generation_v5.finish_pilot_v19',node],check=True,cwd=ROOT)
            update(status='v19_pilot_ready_for_manual_review',active_processes=[],next_steps=['Inspect V19 pilot viewer and generated images.','Read predeclared gate, expand same20 only if passed. Otherwise document failure and implement the next justified generation-stage change.'])
        except BaseException as error:
            update(status='v19_local_run_needs_diagnosis',active_processes=[],last_error=type(error).__name__+':'+str(error),next_steps=['Inspect producer/finisher logs and terminal ledgers. Resume versioned local fixes without changing frozen generation code or reissuing completed requests.'])
            raise


if __name__=='__main__':main(sys.argv[1])
