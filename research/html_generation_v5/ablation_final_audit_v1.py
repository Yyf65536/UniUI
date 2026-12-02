"""Closure invariants for the fixed20 suite; zero new inference calls."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha
from .ablation_report_v2 import OUT, CONTROLS
from .ablation_paths_v2 import factorial_root, backend_root, budget_root, repeat_factorial_root
from .image_only_baseline_v1 import MODELS
from .ablation_audit_v1 import audit


def main():
    result = read(OUT/'RESULTS_CURRENT.json')
    assert result['status'] == 'render_metric_table_complete' and not result['inflight']
    pages = read(CONTROLS/'PROTOCOL.json')['pages']
    assert result['pages'] == pages and len(pages) == 20 and len(set(pages)) == 20
    assert len(result['rows']) == 1980
    assert len({(r['model'], r['page'], r['arm']) for r in result['rows']}) == 1980
    assert len({r['arm'] for r in result['rows']}) == 33
    for m in MODELS:
        arms = {r['arm'] for r in result['rows'] if r['model'] == m}
        for a in arms:
            rows = [r for r in result['rows'] if r['model'] == m and r['arm'] == a]
            assert {r['page'] for r in rows} == set(pages)
            assert all(r['render_status'] not in ['not_run', 'suspended_funding'] for r in rows)
            for r in rows:
                assert r['measurement_status'] != 'pending'
                if r['render_status'] == 'rendered':
                    assert len(r['metrics']) == 14
                else:
                    assert r['metrics'] is None
                if r.get('result_file') and r.get('result_sha256'):
                    assert sha(r['result_file']) == r['result_sha256']
    roots = [CONTROLS, budget_root()]
    roots += [factorial_root(g, c) for g,c in [(1,1),(1,0),(0,1),(0,0)]]
    roots += [backend_root(m) for m in MODELS]
    roots += [repeat_factorial_root(2), repeat_factorial_root(3)]
    audits = [audit(p, closed=True) for p in dict.fromkeys(roots)]
    old = read(ROOT/'outputs/html20-through-three-arms20-accounting-v2-20261110.json')
    all_ = read(OUT/'ALL_PHYSICAL_ACCOUNTING.json')
    arms = read(OUT/'ARM_CALL_ACCOUNTING.json')
    old_ids = {r['request_id'] for r in old['requests']}
    all_ids = {r['request_id'] for r in all_['requests']}
    assert not all_['inflight'] and old_ids <= all_ids
    new_ids = all_ids - old_ids
    arm_new_ids = {i for r in arms['new_unique_by_model'] for i in r['request_ids']}
    assert arm_new_ids == new_ids
    assert sum(r['new_physical_calls'] for r in result['new_call_accounting']) == len(new_ids)
    for f, digest in all_['ledger_bindings'].items():
        assert sha(f) == digest
    repeats = read(OUT/'REPEATED_SAMPLING.json')
    assert repeats['status'] == 'complete' and len(repeats['rows']) == 162
    validity = read(OUT/'GROUP_VALIDITY.json')
    assert len(validity['summaries']) == 24
    assert all(r['terminal_pages'] == 20 for r in validity['summaries'])
    stats = read(OUT/'PAIRED_STATISTICS_V2.json')
    assert stats['results_sha256'] == sha(OUT/'RESULTS_CURRENT.json')
    assert all(len(m['contrasts']) == 15 for m in stats['models'])
    final = read(OUT/'FINAL_TABLE.json')
    assert all(sha(f) == digest for f,digest in final['input_bindings'].items())
    native = []
    for g,c in [(1,1),(1,0),(0,1),(0,0)]:
        f = ROOT/f'outputs/html20-ablation-native-funded-v1-20261110/g{g}c{c}/SUMMARY.json'
        r = read(f)
        assert not r['pending']
        expected = sum(x['render_status'] == 'rendered' for x in result['rows'] if x['arm'] == f'g{g}c{c}_full')
        assert r['checked'] == expected
        native.append(dict(config=f'g{g}c{c}', checked=r['checked'], passed=r['passed'], failed=r['failed_typechecks'], file=str(f), sha256=sha(f)))
    gallery = OUT/'all20-full-funded-review/MANUAL_REVIEW.json'
    assert gallery.exists()
    frozen = ROOT.parent.parent/'ui2code paper/审稿修改/HTML20_ACTIVE_20261110.json'
    assert sha(frozen) == '22a60b45ea0ab09bd255a18103fbee8503a348e7caaa6fafe8b81a75403f4f1b'
    save(OUT/'FINAL_CLOSURE_AUDIT.json', dict(created_utc=datetime.now(timezone.utc).isoformat(), status='passed',
        all_requested_html_experiments_closed=True, planned_table_rows=1980, active_comparison_rows=1680, historical_read_only_rows=300,
        planned_repeat_stage_rows=162, models=MODELS, pages=pages, unique_all_history_physical=len(all_ids), historical_before_suite=len(old_ids), new_suite_physical=len(new_ids),
        inflight=0, native_typechecks=native, native_visual_validation=False, audit_roots=[a['root'] for a in audits],
        final_status_counts=dict(Counter(r['render_status'] for r in result['rows'] if not r['arm'].startswith('historical_'))),
        no_failed_output_imputation=True, no_model_pooling=True, no_quality_selection=True, new_audit_api_calls=0,
        final_table_sha256=sha(OUT/'FINAL_TABLE.json'), report_sha256=sha(OUT/'RESULTS_CURRENT.json'), manual_review_sha256=sha(gallery)))
    print('FINAL_CLOSURE_AUDIT_PASSED', len(new_ids), 'new physical calls', flush=True)


if __name__ == '__main__':
    main()
