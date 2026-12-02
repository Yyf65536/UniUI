"""Audit all200 revised offline cells and paired arithmetic on identical pages."""
from collections import Counter
from pathlib import Path
from statistics import fmean
import json
import math
from viewport_v4.common import ROOT, read, sha, now
from .paper_feedback54 import D, OLD, OUT, MODELS, ARMS, same_dsl

LOWER = {'lpips_alex_v01', 'mae_rgb_01', 'rmse_rgb_01', 'deltaE2000_pixel_mean',
         'deltaE2000_pixel_p95', 'matched_center_distance_diagonal'}
KEYS = ['ssim_rgb_fullframe_v1', 'lpips_alex_v01', 'text_box_iou_coverage', 'matched_center_distance_diagonal']


def valid(value):
    return type(value) in (int, float) and math.isfinite(value)


def write(name, value):
    with (D/name).open('x') as f: json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)


def run():
    protocol = read(D/'PROTOCOL.json'); original = read(OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json')
    assert sha(D/'PROTOCOL.json') == read(D/'PROTOCOL_BINDING.json')['sha256']
    assert all(sha(p) == h for p, h in protocol['inputs'].items())
    assert all(sha(p) == h for p, h in original['bindings'].items())
    assert all(sha(p) == h for p, h in read(OLD/'FREEZE.json').items())
    measured = read(D/'metrics/RESULTS.json')['rows']; assert len(measured) == 1
    mp = read(D/'metrics/PROTOCOL.json')
    for key in ['inputs', 'weights']:
        assert all(sha(p) == h for p, h in mp[key].items())
    rows = read(D/'INITIAL_ROWS.json')
    index = {(r['model'], r['page'], r['arm']): r for r in rows}
    assert len(index) == len(rows) == 200
    for m in measured:
        row = index[m['model'], m['page'], m['arm']]
        assert row['provenance'].startswith('pending') and row['metrics'] is None
        row.update(render_folder=m['render_folder'], metrics=m['metrics'],
                   provenance='fixed feedback_v6 on raw DSL; newly measured missing ablation')
    for r in read(D/'EXACT_INPUT_EQUIVALENCE.json'):
        assert same_dsl(r['raw'], r['oriented'])
        a = index[r['model'], r['page'], 'full']; b = index[r['model'], r['page'], 'minus_orientation']
        assert a['render_folder'] == b['render_folder'] and a['metrics'] == b['metrics']
    names = read(ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json')['metrics']
    assert len(names) == 14
    image_checks = []
    old_index = {(r['model'], r['page'], r['arm']): r for r in original['rows']}
    direct_bindings = []
    for row in rows:
        if row['arm'] != 'direct_rn' or row['metrics'] is None:
            continue
        old = old_index[row['model'], row['page'], row['arm']]
        receipt = Path(old['metric_receipt'])
        assert sha(receipt) == old['metric_receipt_sha256']
        matches = [r for r in read(receipt)['rows'] if (r['model'], r['page'], r['arm']) == (row['model'], row['page'], row['arm'])]
        assert len(matches) == 1
        measured_direct = matches[0]
        assert measured_direct['metrics'] == row['metrics'] == old['metrics']
        folder = Path(measured_direct['render_folder'])
        if not folder.is_absolute(): folder = ROOT/folder
        assert sha(folder/'render/GeneratedScreen.png') == old['image_sha256'] == measured_direct['image_sha256']
        assert row['render_folder'] is None
        row['render_folder'] = str(folder)
        direct_bindings.append({'model': row['model'], 'page': row['page'], 'metric_receipt': str(receipt), 'sha256': sha(receipt), 'render_folder': str(folder)})
    assert len(direct_bindings) == 30
    for row in rows:
        model, page, arm = row['model'], row['page'], row['arm']
        old = old_index[model, page, arm]
        if arm in ('direct_rn', 'minus_feedback', 'raw'):
            assert row['metrics'] == old.get('metrics')
            if arm != 'direct_rn': assert row['render_folder'] == old.get('render_folder')
        if row['render_folder']:
            folder = Path(row['render_folder']); cap = read(folder/'render/GeneratedScreen.json')
            assert cap['typechecked'] and not cap['pageErrors']
            assert isinstance(row['metrics'], dict) and set(row['metrics']) == set(names)
            assert all(v is None or valid(v) for v in row['metrics'].values())
            image_checks.append({'model': model, 'page': page, 'arm': arm, 'image_sha256': sha(folder/'render/GeneratedScreen.png')})
            row['evaluable'] = True
        else:
            assert row['metrics'] is None
            row['evaluable'] = False
            row['unavailable_reason'] = old.get('generation_status', old.get('availability'))
    models = {}; pairs = []
    pages = protocol['pages']
    for model in MODELS:
        models[model] = {}
        for arm in ARMS:
            selected = [index[model, p, arm] for p in pages]
            good = [r for r in selected if r['evaluable']]
            means = {}
            for metric in names:
                samples = [r for r in good if valid(r['metrics'][metric])]
                means[metric] = {'n': len(samples), 'pages': [r['page'] for r in samples],
                    'mean': fmean(r['metrics'][metric] for r in samples) if samples else None}
            models[model][arm] = {'planned': 20, 'evaluable': len(good), 'unavailable': 20-len(good),
                'not_run': 0, 'own_evaluable_means': means,
                'first_generation_is_original_not_retested': True,
                'original_first_evaluable': original['models'][model][arm].get('first_generation_evaluable')}
        for arm in ARMS[1:]:
            common = [p for p in pages if index[model, p, 'full']['evaluable'] and index[model, p, arm]['evaluable']]
            metrics = {}
            for metric in names:
                selected = [p for p in common if all(valid(index[model, p, a]['metrics'][metric]) for a in ('full', arm))]
                full = [index[model, p, 'full']['metrics'][metric] for p in selected]
                other = [index[model, p, arm]['metrics'][metric] for p in selected]
                delta = [a-b for a, b in zip(full, other)]
                signed = [-d if metric in LOWER else d for d in delta]
                means = [fmean(v) if v else None for v in (full, other, delta)]
                if selected:
                    assert math.isclose(means[0]-means[1], means[2], rel_tol=1e-10, abs_tol=1e-12)
                metrics[metric] = {'n': len(selected), 'pages': selected, 'full_mean': means[0], 'other_mean': means[1],
                    'full_minus_other': means[2], 'better_direction': 'lower' if metric in LOWER else 'higher',
                    'page_wins': sum(x > 1e-12 for x in signed), 'page_losses': sum(x < -1e-12 for x in signed),
                    'page_ties': sum(abs(x) <= 1e-12 for x in signed)}
            pairs.append({'model': model, 'other_arm': arm, 'common_evaluable_n': len(common), 'common_pages': common, 'metrics': metrics})
    assert len(pairs) == 8
    # Verify frozen18 paired arithmetic independently, not just copy its summary.
    for pair in original['within_model_pairs']:
        for metric, saved in pair['metrics'].items():
            values = [(old_index[pair['model'], p, 'full']['metrics'][metric], old_index[pair['model'], p, pair['other_arm']]['metrics'][metric]) for p in saved['pages']]
            assert len(values) == saved['n']
            if values:
                assert abs(fmean(a for a,b in values)-saved['full_mean']) < 1e-12
                assert abs(fmean(b for a,b in values)-saved['other_mean']) < 1e-12
    write('ALL_200_CELLS.json', rows)
    result = {'created': now(), 'scope': 'exploratory same-generation fixed20 feedback_v6 reanalysis',
        'models': models, 'within_model_pairs': pairs, 'planned_cells': 200,
        'evaluated_cells': sum(r['evaluable'] for r in rows), 'unavailable_cells': sum(not r['evaluable'] for r in rows),
        'new_api_calls': 0, 'new_renders': len(read(D/'MISSING_OUTPUTS.json')['new_renders']),
        'original_generation_ledger': {k: original['ledger'][k] for k in ['unique_physical_started', 'completed', 'failed', 'open', 'per_model_arm_ledger']},
        'direct_render_path_bindings': direct_bindings,
        'first_generation_effect': 'not retested; original18 results retained',
        'model_ranking_or_composite_score': False, 'no_score_selected_rows': True,
        'strict_thresholds_unchanged_as_diagnostics': True,
        'limits': ['No fresh or held-out generation; feedback revision developed on these same20 sources.',
                   'Ablations change deterministic processing of the same generated DSL, not model generation.',
                   'Direct RN and DSL differ in decomposition/request budgets; no isolated causal DSL claim.',
                   'GUIGroup is borrowed upstream. Neutral and negative metric outcomes remain.',
                   'Geometry/control conformance and first-generation rates are not inferred from quality gains.'],
        'image_checks': image_checks,
        'bindings': {str(p): sha(p) for p in [Path(__file__), D/'PROTOCOL.json', D/'ALL_200_CELLS.json', D/'metrics/RESULTS.json', OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json']}}
    write('AUDIT_REPORT.json', result)
    lines = ['Paper comparison54: fixed feedback_v6, saved generation, all200 cells retained.',
        'GLM first5/20 and final18/20; DeepSeek first15/20 and final20/20 are inherited original-generation results, not new generation.',
        'Compare only within each model on identical both-evaluable pages; every available output scored irrespective of geometry/source gates.',
        'Four displayed metrics emphasize reconstruction/layout for readability; all14 retained in AUDIT_REPORT.json.',
        '|model|comparison|paired n|SSIM RGB full/other ↑|LPIPS full/other ↓|Text IoU full/other ↑|Center error full/other ↓|',
        '|---|---|---|---|---|---|---|']
    for pair in pairs:
        cells = ['{:.6f}/{:.6f}'.format(pair['metrics'][k]['full_mean'], pair['metrics'][k]['other_mean']) for k in KEYS]
        lines.append('|'+pair['model']+'|full vs '+pair['other_arm']+'|'+str(pair['common_evaluable_n'])+'|'+'|'.join(cells)+'|')
    lines += ['', 'Orientation changes only saved GLM267; DeepSeek orientation ablation is identical, not evidence of a universal positive effect.',
        'Revised feedback improves GLM reconstruction means versus no-feedback; DeepSeek gains are small and several text/position metrics regress slightly. Report both.',
        'This revises the deterministic feedback method prospectively; frozen18 scores remain archival and unchanged. It does not establish new first-pass stability.',
        'No additional paid calls. Strict geometry/source-position thresholds remain diagnostic; no requirement that every page passes before reporting paper comparisons.']
    with (D/'REPORT.txt').open('x') as f: f.write('\n'.join(lines)+'\n')
    print('\n'.join(lines[:15]))


if __name__ == '__main__':
    run()
