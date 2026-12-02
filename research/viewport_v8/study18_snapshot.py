"""Join completed evidence into all 200 cells without inventing final outcomes.

The generator owns MATRIX.json. These immutable snapshots supplement it with
metric receipts and separately labelled read-only compilation evidence.
"""
from collections import Counter
from pathlib import Path
import json

from viewport_v4.common import read, save, sha, now
from .study20_v2 import N
from .study18_metric_worker import verify_result


def collect():
    protocol = read(N / 'PROTOCOL.json')
    state = read(N / 'PROGRESS.json')
    assert sha(N / 'PROTOCOL.json') == state['protocol_sha256']
    matrix = read(N / 'MATRIX.json')
    expected = {(m, p, a) for m in protocol['models'] for p in protocol['pages'] for a in protocol['arms']}
    keys = [(r['model'], r['page'], r['arm']) for r in matrix]
    assert len(keys) == len(set(keys)) == 200 and set(keys) == expected
    ready = {}
    for row in matrix:
        if row.get('render_folder'):
            ready.setdefault((row['model'], row['page']), []).append(row)
    metrics, pending_reads = {}, []
    for path in sorted((N / 'metric-batches').glob('*/RESULTS.json')):
        try:
            batch = read(path)['rows']
        except json.JSONDecodeError:
            pending_reads.append(str(path))
            continue  # A live writer is not a terminal metric failure.
        group = {(r['model'], r['page']) for r in batch}
        assert len(group) == 1
        key = next(iter(group))
        if key not in ready:
            continue  # Generator advanced after the matrix snapshot.
        for row in verify_result(path, ready[key]):
            ident = (row['model'], row['page'], row['arm'])
            assert ident not in metrics, 'duplicate metric evidence requires inspection'
            metrics[ident] = (row, path)
    rows = []
    for cell in matrix:
        key = (cell['model'], cell['page'], cell['arm'])
        row = dict(cell)
        row.update(metric_status='pending' if cell.get('render_folder') else 'no_render_evidence',
                   metric_receipt=None, typecheck_preflight=None, method_acceptance_status='pending_common_evaluator')
        if key in metrics:
            metric, path = metrics[key]
            row.update(metrics=metric['metrics'], metric_status=metric['measurement_status'],
                       metric_receipt=str(path), metric_receipt_sha256=sha(path),
                       image_sha256=metric['image_sha256'])
        if cell['arm'] == 'direct_rn' and cell.get('code_path'):
            source = Path(cell['code_path'])
            review = source.parent / 'EXECUTION_REVIEW.json'
            check = source.parent / 'READONLY_TYPECHECK.json'
            row['execution_review_status'] = 'pending'
            if review.exists():
                value = read(review)
                assert value['source_sha256'] == sha(source)
                row['execution_review_status'] = 'reviewed_for_execution' if value['execution_review_passed'] else 'not_approved'
            if check.exists():
                value = read(check)
                assert value['source_sha256'] == sha(source)
                row['typecheck_preflight'] = {
                    'passed': value['typecheck_pass'], 'receipt': str(check),
                    'receipt_sha256': sha(check), 'error_codes': sorted({
                        x['code'] for x in value['diagnostics'] if x['category'] == 'Error'}),
                    'render_success_not_implied': True,
                }
        if cell['availability'] == 'unavailable':
            assert row['metrics'] is None
            row['metric_status'] = 'unavailable_no_render'
        if cell['availability'] == 'not_run':
            assert row['metrics'] is None
            row['metric_status'] = 'not_run'
        rows.append(row)
    counts = {}
    for model in protocol['models']:
        counts[model] = {}
        for arm in protocol['arms']:
            subset = [r for r in rows if r['model'] == model and r['arm'] == arm]
            counts[model][arm] = {'planned_n': len(subset),
                'generation_availability': dict(Counter(r['availability'] for r in subset)),
                'metric_status': dict(Counter(r['metric_status'] for r in subset)),
                'strict_acceptance_not_finalized': True}
    return {'created': now(), 'status': 'live_evidence_snapshot_not_final_statistics',
        'generation_state_observed': state, 'protocol_sha256': sha(N / 'PROTOCOL.json'),
        'rows': rows, 'counts_by_model_and_arm': counts, 'metric_files_still_being_written': pending_reads,
        'formal_matrix_modified': False, 'new_api_calls': 0, 'new_renders': 0,
        'limits': ['Read-only typecheck is separate from actual render availability.',
                   'Geometry-only pass is not strict method acceptance.',
                   'No interim overall success rate, cross-model mean or composite score.']}


if __name__ == '__main__':
    result = collect()
    folder = N / 'evidence-snapshots'
    folder.mkdir(exist_ok=True)
    path = folder / (result['created'].replace(':', '-') + '.json')
    assert not path.exists()
    save(path, result)
    print('Saved', len(result['rows']), 'cells:', path)
    print('Cells with metrics:', sum(r['metrics'] is not None for r in result['rows']))
