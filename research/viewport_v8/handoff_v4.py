"""Publish versioned local progress handoffs; no provider or automation calls."""
import json
from pathlib import Path
from viewport_v4.common import ROOT,read,save,now
from .replay import OUT

def run():
    save(OUT/'REPORT_BUILD_LOCAL_ERROR_2.json',{'created':now(),
        'error':'Transient inline handoff builder rejected before execution: Non-UTF-8 code at stdin line16',
        'no_files_written_by_failed_command':True,'new_api_calls':0,
        'resolution':'Use a stored ASCII builder and read the existing UTF-8 progress text'})
    path=OUT/'ACTIVE_HANDOFF.json';backup=OUT/'ACTIVE_HANDOFF.before-revision4.json'
    assert not backup.exists();backup.write_bytes(path.read_bytes())
    state=read(path);state.update(status='offline_repair_and_within_model_trial_preparation',updated=now(),
        pid=None,active_processes=[],online_calls=60,online_calls_this_v8=60,last_verified_completed_calls=60,
        formal_study_calls=0,physical_cap=None,current_probe=None,next_probe=None,unit_regressions=53,
        node_admissibility_cases=12,source_revision=str(OUT/'SOURCES.revision3.json'),
        source_revision_status='prospective description clarification; source2 remains frozen for development8',
        study_draft=str(OUT/'STUDY_DRAFT.v5.json'),progress_report=str(OUT/'PROGRESS_REPORT.v4.json'),
        latest_offline_ablation=str(OUT/'offline-ablation-11-deepseek177/AUDITED_ARM_TABLE.json'),
        latest_probe_audits=[str(OUT/('full-page-development-8-'+m)/'AUDIT_REPORT.json') for m in ['glm-5.3-flash','deepseek-v4.1-flash']])
    state['open_issues']=read(OUT/'PROGRESS_REPORT.v4.json')['remaining']
    state['next_steps']=[
        'Validate producer_v6 group-local coordinates and source3 descriptions with a new bounded frozen protocol; do not rerun or relabel development8',
        'Improve initial source typography, modal appearance, input extent and notice content; do not shrink accepted fonts',
        'Regress integrated divider-axis and wrapping-cause feedback across fixed ablation arms',
        'Verify actual direct-RN generation readiness with common AST/DOM evaluation',
        'After readiness, freeze and run fixed20 same-model controls and ablations, retaining failed and unrun cells']
    state['latest_probe']=str(OUT/'PROGRESS_REPORT.v4.json');state['historical_initial_probe_cap']=24
    save(path,state)
    paper_root=ROOT.parents[1]/'ui2code paper'
    matches=list(paper_root.rglob('VIEWPORT_V8_WITHIN_MODEL_HANDOFF_20261105.json'));assert len(matches)==1
    paper=matches[0];backup=paper.with_name(paper.stem+'.before-revision4.json')
    assert not backup.exists();backup.write_bytes(paper.read_bytes())
    report=read(OUT/'PROGRESS_REPORT.v4.json');report.update(
        comparison_unit='paired controls and ablations within each fixed model; no model ranking',
        study_plan=str(OUT/'STUDY_DRAFT.v5.json'),active_handoff=str(path))
    save(paper,report)
    backups=OUT/'paper-handoff-backups';backups.mkdir(exist_ok=False)
    addition='\n\n## 2026-11-05 v8: within-model controls and ablations\n\n'
    addition+=(OUT/'PROGRESS_REPORT.v4.txt').read_text(encoding='utf-8')
    addition+='\n[Progress report]('+str(OUT/'PROGRESS_REPORT.v4.txt')+') | [Within-model plan]('+str(OUT/'STUDY_DRAFT.v5.json')+') | [Offline paired arm table]('+str(OUT/'offline-ablation-11-deepseek177/AUDITED_ARM_TABLE.json')+')\n'
    for prefix in ('71_','74_'):
        files=list(paper.parent.glob(prefix+'*.md'));assert len(files)==1
        file=files[0];(backups/file.name).write_bytes(file.read_bytes())
        with file.open('a',encoding='utf-8') as stream:stream.write(addition)
    print('Active handoff, paper handoff and71/74 updated; no active paid process; goal incomplete',flush=True)

if __name__=='__main__':run()
