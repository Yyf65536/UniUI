"""Write an append-only heartbeat record and refresh only the active handoff."""
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter
from copy import deepcopy
import fcntl,json,subprocess
from viewport_v4.common import ROOT,read,save,sha


def main():
    now=datetime.now(timezone.utc).isoformat()
    paper=Path('$STUDY_ROOT/ui2code paper/审稿修改')
    active=paper/'HTML20_CONTINUOUS_ACTIVE_20261110.json'
    out=paper/'HTML20_连续优化V21结案与V22冻结_20261110.json';assert not out.exists()
    run=ROOT/'outputs/html20-v22-joint-typography-20261110'
    closed=ROOT/'outputs/html20-v21-source-ink-20261110/PILOT_FINAL_CLOSURE.json'
    summary=ROOT/'outputs/html20-v21-review-20261110/pilot_SUMMARY.json'
    audit=ROOT/'outputs/html20-v21-review-20261110/pilot_AUDIT.json'
    diagnosis=ROOT/'outputs/html20-v21-review-20261110/LENGTH_TERMINAL_DIAGNOSIS.json'
    cumulative=ROOT/'outputs/html20-continuous-through-v21-accounting-20261110.json'
    protocol=run/'PROTOCOL.json';plan=run/'DEVELOPMENT_PLAN.json'
    assert all(sha(f)==h for f,h in read(protocol)['input_bindings'].items())
    assert all(sha(f)==h for f,h in read(plan)['helper_bindings'].items())
    assert sha(paper/'HTML20_ACTIVE_20261110.json')=='22a60b45ea0ab09bd255a18103fbee8503a348e7caaa6fafe8b81a75403f4f1b'
    ledgers=list(run.rglob('requests.jsonl'))
    events=[json.loads(s) for f in ledgers for s in f.read_text().splitlines()]
    counts=Counter(e['event'] for e in events)
    started={e['request_id'] for e in events if e['event']=='started'}
    ended={e['request_id'] for e in events if e['event'] in ('completed','failed')}
    assert len(started)==counts['started']
    processes=[]
    for line in subprocess.check_output(['ps','-axo','pid,ppid,etime,command'],text=True).splitlines():
        for role in ['launch_pilot_v22','runner_v22','finish_pilot_v22']:
            if ' -m html_generation_v5.'+role+' ' in line:
                pid,ppid,elapsed,command=line.strip().split(None,3)
                processes.append(dict(pid=int(pid),ppid=int(ppid),elapsed=elapsed,role=role,log='/tmp/html20-v22-pilot.log'))
    locks={}
    for f in [ROOT/'outputs/html20-v22-launch.lock',run/'run.lock']:
        with f.open('a') as stream:
            try:fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB);locks[str(f)]='free'
            except BlockingIOError:locks[str(f)]='held'
    first=Counter(read(f)['status'] for f in run.glob('*/groups/*/*/*/FIRST.json'))
    snapshot=dict(checked_utc=now,physical_started=counts['started'],completed=counts['completed'],failed=counts['failed'],
        inflight=len(started-ended),inflight_request_ids=sorted(started-ended),first_group_states=dict(first),
        planned_group_arm_states=84,locks=locks,processes=processes)
    s=read(summary);models={}
    for model,splits in s['models'].items():
        value=deepcopy(splits['all20'])
        for cov in value['coverage'].values():
            cov['planned']=3;cov['completed_render_fraction']=cov['statuses'].get('rendered',0)/3
        models[model]=value
    proof_paths=[ROOT/'outputs'/name/'RESULT.json' for name in [
        'html-v22-font-resolution-20261110','html-v22-joint-typography-compatibility-20261110',
        'html-v22-evidence-tables-20261110','html-v22-launch-compatibility-20261110']]
    files=[closed,summary,audit,diagnosis,cumulative,protocol,plan,*proof_paths,
        ROOT/'outputs/html20-v21-review-20261110/PILOT_MANUAL_VISUAL_REVIEW.json',
        ROOT/'outputs/html20-v22-inputs-20261110/DESIGN_PACKED.json',
        ROOT/'outputs/html-v22-joint-typography-compatibility-20261110/MANUAL_VISUAL_REVIEW.json',Path(__file__).resolve()]
    record=dict(created_utc=now,automation_id='html20',status='v21_closed_v22_paired_pilot_running',human_decision_required=False,
        selected_uniform_method='v11',original_fixed20_unchanged=True,pilot_pages=['1492','1963','2818'],
        v21=dict(closure=read(closed),metrics14_and_five_stage_contrasts_by_model=models,
            terminal_events=read(audit)['terminal_events'],failed_attempt_usage=read(diagnosis)['failures'],
            visual_review=str(ROOT/'outputs/html20-v21-review-20261110/PILOT_MANUAL_VISUAL_REVIEW.json'),
            viewer=str(ROOT/'outputs/html20-v21-pilot-acceptance-20261110/index.html'),
            decision='Rejected. No expansion or per-model mixture. Mean metrics use only successful same-page pairs; failed pages remain in success denominators. Relative gates are null for incomplete subsets.'),
        v22=dict(design=str(ROOT/'outputs/html20-v22-inputs-20261110/DESIGN_PACKED.json'),
            changes=['Add measured100/300 weights and glyph ink height to the existing4-family source font table.',
                'Combine conservative source ink geometry with the already validated V20 positive-text-line-box and surface contract.',
                'Losslessly factor repeated source record fields and common values; identical evidence and explanation in both arms. Ordinary DSL/HTML output schemas retained.'],
            offline_checks=dict(font_resolution_cases=108,font_measurements=10576,source_ocr_rows=661,
                candidate_font_measurements_per_row=16,source_ink_rows=384,historical_record_roundtrips=96,
                current_paired_packed_requests=6,pilot_group_input_symmetry=14,pilot_html_rn_compiles=9,
                reused_bound_legacy_html_rn_byte_checks=60,native_fixture_typecheck=True,fixture_browser=True,
                transient_retry_mock_scenarios=16,new_paid_offline_calls=0),
            offline_failures_preserved=[str(ROOT/'outputs/html-v22-launch-compatibility-20261110-attempt1/ERROR.json')],
            adoption_plan=str(plan),proofs=[str(p) for p in proof_paths],
            current_request_character_counts=read(proof_paths[2])['current_paired_requests'],
            snapshot=snapshot,metrics14=None,metrics_status='Pilot still running; no outcome or token-saving claim.',
            paper_scope='Integrated generation-stage candidate within Mobile perception/grouping/shallow/local DSL/validation/compile/feedback sequence; not an isolated short-prompt ablation. All20 are development. Native checking is not screenshot parity.'),
        accounting=dict(closed_through_v21_unique_physical_calls=2841,through_v21_accounting=str(cumulative),
            ongoing_v22_calls_at_snapshot=len(started),total_unique_physical_calls_at_snapshot=2841+len(started),
            billed_cost_usd=None,note='Legacy cumulative usage totals cover completed requests; V21 failed-call reported tokens are separately preserved. Unknown billing stays unknown; actual arm usage may differ.'),
        next_steps=['Check V22 real processes, both locks and terminal request ledgers before any recovery; do not duplicate launch.',
            'Let launcher finish all45 pilot stage results,14 metrics, native checks, provenance and viewer. Then inspect all successful full captures and failures.',
            'Apply frozen uniform gate. Expand original20 only if all models and generation-stage criteria pass without success regression; otherwise close V22 and use diagnosed failure for next justified variant.'],
        quota=dict(checked_utc=now,remaining_percent=84,reset_cards_available=1,reset_used_this_turn=False,
            note='Codex account usage only; not API account balance.'),
        bindings={str(f):sha(f) for f in files})
    save(out,record)
    handoff=read(active)
    handoff.update(updated_utc=now,latest_round_record=str(out),latest_observation=snapshot,active_processes=processes,
        through_v21_accounting=str(cumulative),early_visual_review=record['v21']['visual_review'],
        next_typed_boundary_diagnosis=str(diagnosis),quota_reset_audit=record['quota'],next_steps=record['next_steps'],
        source_ink_visual_proof=str(ROOT/'outputs/html-v22-joint-typography-compatibility-20261110/MANUAL_VISUAL_REVIEW.json'))
    save(active,handoff)
    print(dict(record=str(out),snapshot=snapshot))


if __name__=='__main__':main()
