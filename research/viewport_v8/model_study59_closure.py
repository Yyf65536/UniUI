"""Read-only independent decimal arithmetic and artifact closure for study59."""
import fcntl
import hashlib
import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, localcontext
from pathlib import Path


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(directory):
    n = Path(directory).resolve()
    audit = read(n / 'AUDIT_REPORT.json')
    rows = read(n / 'ALL_100_CELLS.json')
    protocol = read(n / 'PROTOCOL.json')
    index = {(r['page'], r['arm']): r for r in rows}
    assert len(index) == len(rows) == 100
    assert {p for p, _ in index} == set(protocol['pages'])
    checks = 0

    def mean_check(values, reported):
        nonlocal checks
        if not values:
            assert reported is None
        else:
            with localcontext() as ctx:
                ctx.prec = 50
                expected = sum(Decimal(str(v)) for v in values) / Decimal(len(values))
                assert abs(expected - Decimal(str(reported))) < Decimal('1e-10')
        checks += 1

    for arm, report in audit['arms'].items():
        subset = [r for r in rows if r['arm'] == arm]
        counts = Counter(r['status'] for r in subset)
        assert len(subset) == report['planned'] == 20
        assert all(counts[k] == report[k] for k in ('success', 'failed', 'not_run'))
        if report['first_success'] is not None:
            assert report['first_success'] == sum(r['first_generation_evaluable'] is True for r in subset)
        for key, entry in report['means'].items():
            selected = [r for r in subset if r['status'] == 'success' and r['metrics'][key] is not None]
            assert entry['n'] == len(selected) and entry['pages'] == [r['page'] for r in selected]
            mean_check([r['metrics'][key] for r in selected], entry['mean'])
    for pair in audit['pairs']:
        other = pair['other_arm']
        common = [p for p in protocol['pages'] if all(index[p, a]['status'] == 'success' for a in ('full', other))]
        assert pair['common_pages'] == common and pair['common_n'] == len(common)
        for key, entry in pair['metrics'].items():
            selected = [p for p in common if all(index[p, a]['metrics'][key] is not None for a in ('full', other))]
            assert entry['pages'] == selected and entry['n'] == len(selected)
            av = [index[p, 'full']['metrics'][key] for p in selected]
            bv = [index[p, other]['metrics'][key] for p in selected]
            mean_check(av, entry['full_mean'])
            mean_check(bv, entry['other_mean'])
            mean_check([Decimal(str(a)) - Decimal(str(b)) for a, b in zip(av, bv)], entry['full_minus_other'])
    metrics_count = 0
    unavailable_metrics = []
    for row in rows:
        assert row['model'] == audit['model']
        if row['status'] == 'success':
            assert len(row['metrics']) == 14
            assert all(v is None or math.isfinite(v) for v in row['metrics'].values())
            missing = [k for k, v in row['metrics'].items() if v is None]
            if missing:
                assert row['measurement_status'] == 'evaluated_partial_ocr_unavailable'
                assert row['text_diagnostics']['raw_ocr_unchanged'] and not row['text_diagnostics']['boxes_clamped']
                assert len(missing) == 5
                unavailable_metrics.append(dict(page=row['page'], arm=row['arm'], metrics=missing,
                                                reason=row['text_diagnostics']['measurement_error']))
            metrics_count += 14 - len(missing)
            folder = Path(row['render_folder'])
            capture = read(folder / 'render/GeneratedScreen.json')
            assert capture['typechecked'] and not capture['pageErrors']
            assert sha(folder / 'render/GeneratedScreen.png') == row['image_sha256']
        else:
            assert row['metrics'] is None and row['render_folder'] is None
    for path, expected in audit['bindings'].items():
        assert sha(path) == expected, path
    for name in ('process.lock', 'offline.lock'):
        with (n / name).open('r') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert read(n / 'PROGRESS.json')['pid'] is None
    totals = Counter()
    for arm in ('full', 'direct_rn'):
        ledger = [json.loads(s) for s in (n / arm / 'requests.jsonl').read_text().splitlines()]
        starts = {e['request_id']: e for e in ledger if e['event'] == 'started'}
        ends = {e['request_id']: e for e in ledger if e['event'] != 'started'}
        assert len(starts) + len(ends) == len(ledger) and starts.keys() == ends.keys()
        assert len(starts) == audit['ledger'][arm]['started'] <= (110 if arm == 'full' else 25)
        for e in ends.values():
            if e['event'] == 'completed':
                assert e['response_model'] == audit['model']
                totals['known_total_tokens'] += e['usage']['total_tokens']
            else:
                assert e['usage'] is None
                totals['failed_usage_unknown_requests'] += 1
        totals['physical_requests'] += len(starts)
    assert totals['physical_requests'] <= 135
    result = dict(created=datetime.now(timezone.utc).isoformat(), model=audit['model'],
                  decimal_arithmetic_checks=checks, planned_cells=100,
                  statuses=dict(Counter(r['status'] for r in rows)), finite_metric_values=metrics_count,
                  unavailable_metric_evidence=unavailable_metrics, all14_metric_keys_present=True,
                  all_audit_bindings_verified=True, process_and_offline_locks_released=True,
                  new_api_calls=0, audit_sha256=sha(n / 'AUDIT_REPORT.json'), **totals)
    with (n / 'INDEPENDENT_CLOSURE_CHECK.json').open('x') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    run(sys.argv[1])
