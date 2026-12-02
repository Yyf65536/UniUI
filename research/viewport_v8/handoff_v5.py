"""Versioned progress and study handoff; does not call a provider."""
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from .replay import OUT


def run():
    ledger = read(OUT / 'LEDGER_AUDIT.v6.json')
    assert ledger['unique_physical_requests'] == 72 and ledger['open_requests'] == 0
    models = ('glm-5.3-flash', 'deepseek-v4.1-flash')
    report = {'created': now(), 'status': 'repairs_in_progress_formal20_unrun',
              'comparison_unit': 'same model and page paired across arms; no model ranking',
              'new_physical_requests_this_continuation': 12, 'V8_ledger': ledger,
              'development12': {m: read(OUT / ('full-page-development-12-' + m) / 'AUDIT_REPORT.json') for m in models},
              'development14': {m: read(OUT / ('ink-stage-development-14-' + m) / 'AUDIT_REPORT.json') for m in models},
              'formal_study_calls': 0, 'python_tests': 64, 'node_admissibility_cases': 12,
              'historical_hash_audit': str(OUT / 'HISTORY_RECHECK.v5.json'),
              'next_producer': 'producer_v9 with owned_root_wire; prospective, no online validation yet',
              'remaining': [
                  'GLM development12 first stages2/4 and development14 initial batch rejected for root extents plus margins',
                  'Source-owned root interface implemented offline only; needs separately frozen first-generation validation',
                  'DeepSeek development14 hybrid passes geometry/anchor gate but notice remains offset; not a full-page first success',
                  'Common actual direct-RN generation readiness remains unrun',
                  'Freeze and execute20 fixed same-model controls/ablations after readiness; preserve failures and not_run cells'],
              'old_scores_unchanged': True, 'no_posthoc_font_shrink_or_content_drop': True,
              'active_processes': [], 'progress_text': str(OUT / 'PROGRESS_REPORT.v5.txt')}
    assert not (OUT / 'PROGRESS_REPORT.v5.json').exists(); save(OUT / 'PROGRESS_REPORT.v5.json', report)
    plan = read(OUT / 'STUDY_DRAFT.v5.json')
    plan.update(revision=6, updated=now(), online_study_started=False)
    plan['matching']['inputs'] = 'same source3 canonical images, OCR, source palette, group-local coordinate and conservative raster ink/color evidence; identical for full and direct arms'
    plan['prospective_pipeline'].update(input='producer_v9 with source3 and source-owned-root-v1; not online validated',
                                       validation='owned_root_wire then unchanged canonical/source and strict render gates',
                                       direct_input='direct_rn_v2 shares the source evidence; no generated DSL')
    plan['readiness_status'].update(regressions='64 Python tests and12 RN cases passed',
        fresh_development12='one full177/model: GLM2/4 first stages, DeepSeek4/4; both final geometry fail; both editor control extents now pass',
        source_ink_development14='one initial3-group batch/model: GLM rejected root margin overflow; DeepSeek valid; hybrid geometry and4/5 anchors pass, notice still offset',
        common_evaluator='shared evaluation implemented; direct/full source evidence identical for8 groups on177; actual direct generation still unrun',
        study_start_allowed=False)
    plan['development_calls_so_far'] = dict(ledger['by_requested_model'], total=72, formal_study_calls=0,
                                          not_combined_with_original_or_v3_v7=True)
    plan['important_limits'].append('source-owned-root-v1 is a prospective generation interface change: root framing is host-bound from fixed groups; no conversion/relabeling of old model responses, and no claim of an isolated causal benefit from this change.')
    plan['structure_adaptation_diagnostic_ablation']['root_binding_limit'] = 'Removing prospective host root binding would require fresh matched generation under the old root interface; offline removal from a dimension-free response is not a valid counterfactual. No causal root-binding claim is planned from current probes.'
    assert not (OUT / 'STUDY_DRAFT.v6.json').exists(); save(OUT / 'STUDY_DRAFT.v6.json', plan)
    path = OUT / 'ACTIVE_HANDOFF.json'; backup = OUT / 'ACTIVE_HANDOFF.before-revision5.json'
    assert not backup.exists(); backup.write_bytes(path.read_bytes())
    state = read(path)
    state.update(updated=now(), status=report['status'], pid=None, active_processes=[],
                 current_probe=None, next_probe=None, current_probe_physical_cap=None, current_probe_combined_cap=None,
                 online_calls=72, online_calls_this_v8=72, last_verified_completed_calls=72, formal_study_calls=0,
                 unit_regressions=64, progress_report=str(OUT / 'PROGRESS_REPORT.v5.json'),
                 latest_probe=str(OUT / 'PROGRESS_REPORT.v5.json'), study_draft=str(OUT / 'STUDY_DRAFT.v6.json'),
                 open_issues=report['remaining'], next_steps=report['remaining'][1:],
                 prospective_generation_interface='source-owned-root-v1, producer_v9, owned_root_wire; not yet used online',
                 latest_probe_audits=[str(OUT / ('ink-stage-development-14-' + m) / 'AUDIT_REPORT.json') for m in models])
    save(path, state)
    paper_root = ROOT.parents[1] / 'ui2code paper'
    papers = list(paper_root.rglob('VIEWPORT_V8_WITHIN_MODEL_HANDOFF_20261105.json')); assert len(papers) == 1
    paper = papers[0]; backup = paper.with_name(paper.stem + '.before-revision5.json')
    assert not backup.exists(); backup.write_bytes(paper.read_bytes())
    save(paper, dict(report, study_plan=str(OUT / 'STUDY_DRAFT.v6.json'), active_handoff=str(path)))
    backups = OUT / 'paper-handoff-backups-development14'; backups.mkdir(exist_ok=False)
    addition = '\n\n## 2026-11-05 v8 development12/14 update\n\n' + (OUT / 'PROGRESS_REPORT.v5.txt').read_text(encoding='utf-8')
    addition += '\n[Progress](' + str(OUT / 'PROGRESS_REPORT.v5.txt') + ') | [Within-model plan](' + str(OUT / 'STUDY_DRAFT.v6.json') + ')\n'
    for prefix in ('71_', '74_'):
        files = list(paper.parent.glob(prefix+'*.md')); assert len(files) == 1
        p = files[0]; (backups / p.name).write_bytes(p.read_bytes())
        with p.open('a', encoding='utf-8') as stream:
            stream.write(addition)
    print('Progressv5, planv6, active handoff, paper handoff and71/74 updated; formal20 remains unrun')


if __name__ == '__main__':
    run()
