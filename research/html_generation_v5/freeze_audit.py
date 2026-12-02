"""Verify the frozen extension and the complete, immutable metric population."""
from collections import Counter
from datetime import datetime
import json
import math
from pathlib import Path
from viewport_v4.common import read, save, sha
from .runner import ARMS


def audit(run, summary, output):
    protocol = read(run / 'PROTOCOL.json')
    freeze = read(run / 'METHOD_FREEZE.json')
    cohort = read(protocol['cohort'])
    report = read(summary)
    assert report['run'] == str(run)
    assert report['pending'] == []
    assert sha(run / 'PROTOCOL.json') == freeze['protocol_sha256'] == report['protocol_sha256']
    assert sha(protocol['cohort']) == freeze['cohort_sha256']
    assert freeze['old10_complete'] and not freeze['extension10_local_generation_started']
    for field in ('code_and_source_bindings', 'development_result_bindings'):
        assert all(sha(f) == h for f, h in freeze[field].items()), field
    assert len(freeze['development_result_bindings']) == 150
    frozen_at = datetime.fromisoformat(freeze['frozen_utc'])
    extension_requests = []
    group_rows = []
    cases = read(protocol['sources'])
    for model in protocol['models']:
        for page in protocol['pages']:
            for arm in ('dsl', 'html'):
                for group in cases[page]['entry']['preflight']['groups']:
                    folder = run / model / 'groups' / page / arm / group['id']
                    first, final = read(folder / 'FIRST.json'), read(folder / 'FINAL.json')
                    events = [json.loads(line) for line in (folder / 'requests.jsonl').read_text().splitlines()]
                    starts = [e for e in events if e['event'] == 'started']
                    terminal = {e['request_id'] for e in events if e['event'] in ('completed', 'failed')}
                    assert 1 <= len(starts) <= protocol['group_physical_cap']
                    assert all(e['request_id'] in terminal for e in starts)
                    group_rows.append(dict(model=model, page=page, arm=arm, group=group['id'],
                        first_status=first['status'], first_attempt=first.get('attempt'),
                        final_status=final['status'], physical_calls=len(starts),
                        visual_correction_attempted=final.get('correction_attempted', False),
                        final_reason=final.get('reason')))
                    if page in cohort['extension10']:
                        for event in starts:
                            assert datetime.fromisoformat(event['timestamp_utc']) >= frozen_at
                            assert Path(event['request_file']).is_relative_to(run)
                            extension_requests.append(dict(request_id=event['request_id'],
                                timestamp_utc=event['timestamp_utc'], request_file=event['request_file'],
                                request_sha256=sha(event['request_file'])))
    expected = {(m, p, a) for m in protocol['models'] for p in protocol['pages'] for a in ARMS}
    actual = {(r['model'], r['page'], r['arm']) for r in report['rows']}
    assert len(report['rows']) == len(actual) and actual == expected
    metric_names = None
    unavailable_metrics = []
    for row in report['rows']:
        assert sha(row['result_file']) == row['result_sha256']
        if row['render_status'] == 'rendered':
            assert sha(Path(row['render_folder']) / 'render/GeneratedScreen.png') == row['image_sha256']
            metrics = row['metrics']
            assert len(metrics) == 14
            for name, value in metrics.items():
                if value is None:
                    assert row['measurement_status'] == 'evaluated_partial_ocr_unavailable'
                    assert row['text_diagnostics'].get('measurement_error')
                    unavailable_metrics.append(dict(model=row['model'],page=row['page'],arm=row['arm'],metric=name,
                        reason=row['text_diagnostics']['measurement_error']))
                elif value == '+Infinity':
                    assert name == 'psnr_rgb_db' and metrics['rmse_rgb_01'] == 0
                else:
                    assert math.isfinite(value)
            if metric_names is None:
                metric_names = set(metrics)
            assert set(metrics) == metric_names
            assert abs(metrics['ssim_gray_fullframe_v1'] - row['previous_ssim']) < 1e-12
        else:
            assert not row.get('metrics')
    # Follow copied metric reports to their original, hash-bound evaluation
    # protocols. Reuse is only of measurements, never of a changed screenshot.
    origins = {}
    def origin(file, seen=None):
        file = Path(file).resolve()
        seen = set(seen or ())
        assert file not in seen, 'METRIC_CACHE_CYCLE'
        seen.add(file)
        protocol_file = file.parent/'PROTOCOL.json'
        if protocol_file.exists():
            origins[str(protocol_file)] = read(protocol_file)
            return
        cache_file = file.parent.parent/'METRIC_CACHE_IMPORT.json'
        cache = read(cache_file)
        item = next(x for x in cache['imports'] if Path(x['destination']).resolve() == file)
        assert sha(item['source']) == sha(file) == item['sha256']
        origin(item['source'], seen)
    for file in summary.parent.glob('*/RESULTS.json'):
        origin(file)
    verified_hashes = {}
    for metric_protocol in origins.values():
        for file, digest in {**metric_protocol['inputs'], **metric_protocol['weights']}.items():
            if file not in verified_hashes:
                verified_hashes[file] = sha(file)
            assert verified_hashes[file] == digest, 'METRIC_INPUT_DRIFT:' + file
    group_stats = []
    for model in protocol['models']:
        for split, pages in [('all20', cohort['pages']), ('development10', cohort['original10']), ('extension10', cohort['extension10'])]:
            for arm in ('dsl', 'html'):
                rows = [r for r in group_rows if r['model'] == model and r['page'] in pages and r['arm'] == arm]
                page_rows = {p: [r for r in rows if r['page'] == p] for p in pages}
                group_stats.append(dict(model=model, split=split, arm=arm, groups=len(rows),
                    accepted_without_structural_retry=sum(r['first_status'] == 'accepted' and r['first_attempt'] == 1 for r in rows),
                    accepted_after_structural_validation=sum(r['first_status'] == 'accepted' for r in rows),
                    accepted_final=sum(r['final_status'] == 'accepted' for r in rows),
                    pages_all_groups_first_attempt=sum(all(r['first_status'] == 'accepted' and r['first_attempt'] == 1 for r in rs) for rs in page_rows.values()),
                    pages_planned=len(pages), physical_calls=sum(r['physical_calls'] for r in rows),
                    visual_correction_attempted=sum(r['visual_correction_attempted'] for r in rows)))
    save(output, dict(status='passed', run=str(run), summary=str(summary), summary_sha256=sha(summary),
        method_freeze=str(run / 'METHOD_FREEZE.json'), method_freeze_sha256=sha(run / 'METHOD_FREEZE.json'),
        frozen_utc=freeze['frozen_utc'], all_frozen_bindings_unchanged=True,
        development_result_bindings_verified=150, planned_page_stage_cells=len(expected),
        observed_page_stage_cells=len(actual), render_statuses=dict(Counter(r['render_status'] for r in report['rows'])),
        metric_names=sorted(metric_names or []), all_successful_images_bound=True,
        all_successful_metrics_complete=not unavailable_metrics, unavailable_metrics=unavailable_metrics,
        metric_protocols_verified={f:sha(f) for f in origins}, metric_input_files_verified=len(verified_hashes),
        extension_requests_after_freeze=True, extension_requests=extension_requests,
        group_statistics=group_stats, groups=group_rows,
        interpretation='Extension local calls follow method freeze; source-only shallow plans were prepared earlier. Original10 are development. One realization per method/model/page, not independent replications. First-attempt structural acceptance and eventual page render success are reported separately. Transport-normalized acceptance is not strict-wire acceptance. No post-extension method tuning in this primary run.'))
    print(dict(status='passed', cells=len(actual), extension_calls=len(extension_requests)))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('summary', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    audit(args.run.resolve(), args.summary.resolve(), args.output.resolve())
