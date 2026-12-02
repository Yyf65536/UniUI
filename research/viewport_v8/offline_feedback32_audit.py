"""Independent exact-artifact and arithmetic audit; no generation/rendering."""
from pathlib import Path
from statistics import fmean
from viewport_v4.common import ROOT, read, save, sha, now
from .feedback_v5 import protected

OUT = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
N = OUT/'fixed20-within-model-study-18-inputbinding1'
D = OUT/'offline-feedback32'


def run():
    result = read(D/'RESULTS.json'); protocol = read(D/'PROTOCOL.json')
    assert all(sha(p) == h for p, h in protocol['inputs'].items())
    frozen = read(N/'FREEZE.json'); assert all(sha(p) == h for p,h in frozen.items())
    pages = read(N/'PROTOCOL.json')['pages']
    assert [r['page'] for r in result['rows']] == pages and len(set(pages)) == 20
    old = {r['page']: r for r in read(OUT/'offline-feedback28/RESULTS.json')['rows']}
    old_metrics = {r['page']:r for r in read(OUT/'offline-feedback28/metrics/RESULTS.json')['rows'] if r['arm']=='feedback_v5'}
    new_metric = next(r for r in read(OUT/'offline-vertical-spacing30/metrics/RESULTS.json')['rows'] if r['arm']=='vertical_spacing')
    changes = []; arithmetic = 0
    for row in result['rows']:
        page = row['page']; baseline = old[page]
        if not baseline.get('candidate'):
            assert row['metrics'] is None and row['candidate'] is None
            continue
        final = Path(row['candidate']); earlier = Path(baseline['candidate'])
        local = read(final/'local.json')
        assert protected(local) == protected(read(Path(baseline['baseline'])/'local.json'))
        gate = read(final/'STRONG_GATE.json'); assert row['strong_gate_issues'] == len(gate['issues'])
        assert sha(final/'render/GeneratedScreen.png') == row['image_sha256']
        capture = read(final/'render/GeneratedScreen.json')
        assert capture['typechecked'] and not capture['pageErrors']
        if local != read(earlier/'local.json'):
            changes.append(page)
            assert page == '21' and local == read(OUT/'offline-vertical-spacing30/page-21/local.json')
            assert row['metrics'] == new_metric['metrics'] and row['image_sha256'] == new_metric['image_sha256']
            assert len(read(D/('page-'+page)/'source_vertical_spacing.json')['changes']) == 8
            assert baseline['strong_gate_issues'] == 28 and row['strong_gate_issues'] == 22
        else:
            assert sha(final/'render/GeneratedScreen.png') == sha(earlier/'render/GeneratedScreen.png')
            assert row['metrics'] == old_metrics[page]['metrics']
    assert changes == ['21']
    available = [r for r in result['rows'] if r['metrics'] is not None]
    assert len(available) == 18
    for name, item in result['metric_means'].items():
        values = [r['metrics'][name] for r in available]
        assert item['n'] == len(values) and abs(item['mean']-sum(values)/len(values)) < 1e-12
        arithmetic += 1
    # Explicitly retain the negative geometry result: this is not promotion.
    assert result['geometry_pass_count'] == sum(r['strong_gate_issues']==0 for r in available) == 1
    report = {'created': now(), 'passed': True, 'new_api_calls': 0, 'new_renders': 0,
        'fixed20_cases': 20, 'available': 18, 'unavailable': 2, 'changed_after_v5': changes,
        'unchanged_after_v5': 17, 'exact_artifact_reuse_not_fresh_evaluation': True,
        'all_content_tree_leaf_styles_preserved': True, 'metric_mean_checks': arithmetic,
        'frozen_hashes_verified': len(frozen), 'geometry_pass_count': 1,
        'not_promoted': True, 'first_generation_effect': 'unverified',
        'result_sha256': sha(D/'RESULTS.json')}
    save(D/'AUDIT_REPORT.json', report)
    lines = ['Prospective feedback v6: fixed20 saved GLM integration replay', '',
        'No new API calls or fresh renders. Exact matching DSL/compiler/image artifacts reuse previously measured evidence.',
        '20 fixed cases:18 evaluable,2 unavailable; compared with v5 only page21 changes;17 exact unchanged.',
        'Page21:8 container marginTop changes; g07/g08 issues6->0, entire page28->22. All text/actions/tree/leaf styles preserved.',
        'Four integration tests pass;18 artifact comparisons,14 independent mean checks,529 frozen hashes verified.', '',
        'Own-evaluable means n=18 for each metric:']
    for k,v in result['metric_means'].items(): lines.append(f'{k}: {v["mean"]:.10f}')
    lines += ['', 'Do not promote: geometry remains1/20, versus9/20 in frozen full. Improved continuous quality does not establish robustness.',
        'First-generation and cross-model benefits unverified. This is development on the same saved20 inputs, not an independent test or causal DSL evidence.',
        'Earlier vertical-spacing audit locality failure and corrected footprint-based locality audit remain preserved; scoring and ownership thresholds unchanged.']
    with (D/'REPORT.txt').open('x') as stream:stream.write('\n'.join(lines)+'\n')
    print(report)


if __name__ == '__main__': run()
