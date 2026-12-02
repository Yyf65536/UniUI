"""Read-only re-audit and paper tables for the completed bounded comparison.

Does not call a model, render, replace frozen scores, or infer improved first pass.
"""
import json
import math
from collections import Counter
from pathlib import Path
from statistics import fmean

from viewport_v4.common import ROOT, now, read, sha
from .study18_audit import collect

O = ROOT / 'outputs/viewport-v8-repair-ablation-20261105'
OLD = O / 'fixed20-within-model-study-18-inputbinding1'
REV = O / 'paper-feedback-v6-within-model54'
D = O / 'paper-delivery55'
METRICS = ['ssim_rgb_fullframe_v1', 'lpips_alex_v01',
           'text_box_iou_coverage', 'matched_center_distance_diagonal']


def put(name, value):
    with (D / name).open('x') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)


def textfile(name, lines):
    with (D / name).open('x') as f:
        f.write('\n'.join(lines) + '\n')


def run():
    assert not D.exists(), 'Never overwrite an existing delivery'
    original = read(OLD / 'FINAL_WITHIN_MODEL_AUDIT.v1.json')
    revised = read(REV / 'AUDIT_REPORT.json')
    protocol = read(OLD / 'PROTOCOL.json')
    # Re-read each request, response, declared model, image binding and cap.
    ledger = collect()
    for key in ('unique_physical_started', 'completed', 'failed', 'open', 'per_model_arm_ledger'):
        assert ledger[key] == original['ledger'][key]
    assert ledger['open'] == 0
    for path, digest in original['bindings'].items():
        assert sha(path) == digest
    for path, digest in read(REV / 'CLOSURE_HASHES.json').items():
        assert sha(path) == digest
    current_rows = read(REV / 'ALL_200_CELLS.json')
    index = {(r['model'], r['page'], r['arm']): r for r in current_rows}
    assert len(index) == len(current_rows) == 200
    source = read(OLD / 'SOURCES.json')
    old_index = {(r['model'], r['page'], r['arm']): r for r in original['rows']}
    availability = []; accepted_bindings = {}; usage = []
    for model in protocol['models']:
        for arm in ('full', 'direct_rn'):
            first_pages = []; evaluable_pages = []; failed_pages = []
            for page in protocol['pages']:
                row = old_index[model, page, arm]
                available = row['measured_availability'] == 'evaluable'
                folder = OLD / model / arm / ('page-' + page)
                if arm == 'full':
                    receipts = list(folder.glob('*-*/ACCEPTED.json'))
                    n = len(source[page]['preflight']['groups'])
                    first = available and len(receipts) == math.ceil(n / 12) + math.ceil(n / 3) and all(read(p)['attempt'] == 1 for p in receipts)
                else:
                    receipts = [folder / 'v1.VALIDATION.json'] if (folder / 'v1.VALIDATION.json').exists() else []
                    first = available and bool(receipts) and read(receipts[0])['valid']
                accepted_bindings.update({str(p): sha(p) for p in receipts})
                assert first == (row.get('first_generation_evaluable') is True)
                assert available == index[model, page, arm]['evaluable']
                if first: first_pages.append(page)
                (evaluable_pages if available else failed_pages).append(page)
            stats = original['models'][model][arm]
            assert len(first_pages) == stats['first_generation_evaluable']
            assert len(evaluable_pages) == stats['evaluable']
            reqs = [r for r in ledger['requests'] if (r['model'], r['arm']) == (model, arm)]
            known = [r['usage'] for r in reqs if r['usage'] is not None]
            usage.append({'model': model, 'arm': arm, **ledger['per_model_arm_ledger'][model + '/' + arm],
                          'known_input_tokens': sum(u['input_tokens'] for u in known),
                          'known_output_tokens': sum(u['output_tokens'] for u in known),
                          'unknown_usage_requests': len(reqs) - len(known),
                          'response_model_counts': dict(Counter(r.get('response_model') for r in reqs)),
                          'amount': None, 'amount_status': 'not inferred from token counts'})
            availability.append({'model': model, 'arm': arm, 'planned': 20,
                                 'first_evaluable': len(first_pages), 'final_evaluable': len(evaluable_pages),
                                 'unavailable': len(failed_pages), 'not_run': stats['not_run'],
                                 'first_pages': first_pages, 'evaluable_pages': evaluable_pages,
                                 'unavailable_pages': failed_pages})
    for pair in revised['within_model_pairs']:
        for metric, result in pair['metrics'].items():
            pages = [p for p in protocol['pages'] if all(index[pair['model'], p, arm]['evaluable'] and
                     type(index[pair['model'], p, arm]['metrics'][metric]) in (int, float) and
                     math.isfinite(index[pair['model'], p, arm]['metrics'][metric])
                     for arm in ('full', pair['other_arm']))]
            assert pages == result['pages'] and len(pages) == result['n']
            full = [index[pair['model'], p, 'full']['metrics'][metric] for p in pages]
            other = [index[pair['model'], p, pair['other_arm']]['metrics'][metric] for p in pages]
            assert abs(fmean(full) - result['full_mean']) < 1e-12
            assert abs(fmean(other) - result['other_mean']) < 1e-12
    failures = []
    for old in original['failures']:
        model, page, arm = old['model'], old['page'], old['arm']
        folder = OLD / model / arm / ('page-' + page)
        result_path = folder / 'RESULT.json'
        record = {k: old[k] for k in ('model', 'page', 'arm', 'category', 'compiler_error_codes')}
        record['metrics'] = None
        record['result'] = str(result_path)
        record['result_sha256'] = sha(result_path)
        assert read(result_path) == old['original_result']
        if old['measurement']:
            log = Path(old['measurement']['folder']) / 'render.log'
            record['render_log'] = str(log)
            record['render_log_sha256'] = sha(log)
        failures.append(record)
    D.mkdir()
    put('REQUEST_LEDGER_REAUDIT.json', ledger)
    put('AVAILABILITY_AND_USAGE.json', {'availability': availability, 'usage': usage,
                                     'first_response_definition': protocol['first_definition'],
                                     'accepted_bindings': accepted_bindings})
    put('FAILURES.json', failures)
    lines = [r'\begin{tabular}{llrrrr}', r'\hline',
             r'Model & Arm & First / 20 & Final / 20 & Unavailable & Requests \\', r'\hline']
    for row, cost in zip(availability, usage):
        name = 'Full' if row['arm'] == 'full' else 'Direct RN'
        lines.append(f"{row['model']} & {name} & {row['first_evaluable']} & {row['final_evaluable']} & {row['unavailable']} & {cost['started']} " + r'\\')
    lines += [r'\hline', r'\end{tabular}',
              '% Original generation rates; offline v6 does not constitute new first-pass trials.',
              '% Unknown connection-failure usage is not imputed. Budget includes failed requests.']
    textfile('availability.tex', lines)
    labels = {'direct_rn': 'Direct RN', 'minus_orientation': 'Without orientation',
              'minus_feedback': 'Without feedback', 'raw': 'Raw generated DSL'}
    lines = [r'\begin{tabular}{llrrrrr}', r'\hline',
             r'Model & Comparator & $n$ & SSIM $\uparrow$ & LPIPS $\downarrow$ & Text IoU $\uparrow$ & Center error $\downarrow$ \\', r'\hline']
    for pair in revised['within_model_pairs']:
        values = [f"{pair['metrics'][k]['full_mean']:.6f}/{pair['metrics'][k]['other_mean']:.6f}" for k in METRICS]
        lines.append(' & '.join([pair['model'], labels[pair['other_arm']], str(pair['common_evaluable_n'])] + values) + r' \\')
    lines += [r'\hline', r'\end{tabular}',
              '% Each value is full-v6 / comparator, on identical paired pages within the model.',
              '% The ablations hold generated DSL fixed; this is a development-set offline reanalysis.',
              '% Text IoU and center error use matched OCR text; these are not all-component metrics.',
              '% All 14 metrics and page lists remain available in metrics_appendix.tex and the JSON audit.']
    textfile('paired_quality.tex', lines)
    lines = ['% All14 metrics, per-metric n; no composite score or model pooling.']
    for pair in revised['within_model_pairs']:
        lines += ['% ' + pair['model'] + ' / ' + pair['other_arm'], r'\begin{tabular}{lrrrr}',
                  r'Metric & $n$ & Full-v6 & Comparator & Difference \\', r'\hline']
        for key, v in pair['metrics'].items():
            label = key.replace('_', r'\_')
            lines.append(f"{label} & {v['n']} & {v['full_mean']:.8f} & {v['other_mean']:.8f} & {v['full_minus_other']:.8f} " + r'\\')
        lines += [r'\end{tabular}', '']
    textfile('metrics_appendix.tex', lines)
    put('AUDIT.json', {'created': now(), 'new_api_calls': 0, 'new_renders': 0,
                      'original_generation_pages_checked': 80, 'matrix_cells_checked': 200,
                      'paired_metric_arithmetic_checks': 112, 'first_final_rates_recomputed': True,
                      'requests_rechecked': ledger['unique_physical_started'], 'open_requests': 0,
                      'frozen_history_verified': True, 'revised54_closure_verified': True,
                      'original_results_replaced': False,
                      'remaining_limits': ['GLM first-generation evaluability remains5/20; no claim of solved universal stability.',
                                           'No held-out or repeated-draw confirmation; these20 pages were used during development.',
                                           'Several baseline failures are API/type compatibility or output-length failures, not perceptual mismatch.',
                                           'Full vs direct RN has unequal decomposition and request budgets.',
                                           'Offline v6 quality gains do not imply geometry gains; all negative/null ablations retained.'],
                      'bindings': {str(p): sha(p) for p in [Path(__file__), OLD/'PROTOCOL.json', OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json',
                                                           REV/'AUDIT_REPORT.json', REV/'ALL_200_CELLS.json', REV/'CLOSURE_HASHES.json']}})
    print({'directory': str(D), 'availability': availability, 'physical_requests': ledger['unique_physical_started']})


if __name__ == '__main__':
    run()
