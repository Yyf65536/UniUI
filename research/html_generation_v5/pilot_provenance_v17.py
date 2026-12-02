"""Verify all20 development results and the symmetric no-new-wrap guard."""
from collections import Counter
from datetime import datetime
import json
import math
from pathlib import Path
from viewport_v4.common import read, save, sha
from .runner import ARMS


def audit(run, summary, output):
    protocol = read(run / 'PROTOCOL.json')
    pilot_pages=read(run/'DEVELOPMENT_PLAN.json')['pilot_pages']
    protocol=dict(protocol,pages=pilot_pages)
    cohort = read(protocol['cohort'])
    report = read(summary)
    assert report['run'] == str(run)
    unrun = set(read(run/'PROTOCOL.json')['pages']) - set(pilot_pages)
    assert len(report['pending']) == len(unrun) * len(protocol['models']) * len(ARMS)
    assert all(row[1] in unrun for row in report['pending'])
    assert sha(run / 'PROTOCOL.json') == report['protocol_sha256']
    assert 'All20 are now development/regression' in protocol['cohort_use']
    assert all(sha(f) == h for f,h in protocol['input_bindings'].items())
    plan = run/'DEVELOPMENT_PLAN.json'
    assert plan.exists()
    extension_requests = []
    group_rows = []
    cases = {p:c for p,c in read(protocol['sources']).items() if p in pilot_pages}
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
    # Independently reconstruct each guard decision from recorded source/DOM
    # evidence, then verify that fallback keeps canonical content byte-identical.
    from collections import defaultdict
    from viewport_v8.source_layout import norm
    guards=[]
    for model in protocol['models']:
        for page in protocol['pages']:
            for arm in ('dsl','html'):
                candidate=run/model/('candidate_dsl' if arm=='dsl' else 'candidate_html')/f'page-{page}'
                receipt=candidate/'WRAP_GUARD.json';guard=read(receipt)
                assert guard['metric_selection'] is False
                assert all(sha(f)==h for f,h in guard['bindings'].items())
                original=run/model/('raw' if arm=='dsl' else 'direct_initial')/f'page-{page}'
                original_status=read(original/'RESULT.json')['status']
                if original_status=='rendered':
                    constraints=read(original/'CONSTRAINTS.json')
                else:
                    assert not (original/'CONSTRAINTS.json').exists()
                    assert all(not read(run/model/'groups'/page/arm/g['id']/'FINAL.json').get('correction_attempted') for g in cases[page]['entry']['preflight']['groups'])
                    constraints={'groups':{}}
                for name,evidence in constraints.items():
                    if name.endswith('_bindings'):
                        assert all(sha(f)==h for f,h in evidence.items()),name
                status=read(candidate/'RESULT.json')['status']
                if status=='rendered':
                    assert original_status=='rendered'
                    found=defaultdict(list)
                    for row in read(candidate/'DOM_WRAP_GUARD.json')['rows']:
                        found[(row['group'],row['key'])].append(row)
                    after=defaultdict(set)
                    for (gid,key),rows in found.items():
                        if len(rows)==1 and len(rows[0]['lines'])>1:after[gid].add(key)
                    before={gid:{norm(r['text']) for r in rows if r.get('kind')=='source_single_line_wrapped'} for gid,rows in constraints['groups'].items()}
                    expected_reject={gid:sorted(keys-before.get(gid,set())) for gid,keys in after.items() if keys-before.get(gid,set())}
                else:
                    expected_reject={g['id']:['candidate_page_render_failed'] for g in cases[page]['entry']['preflight']['groups']}
                actual={c['group']:c for c in guard['changes']}
                for g in cases[page]['entry']['preflight']['groups']:
                    gid=g['id'];folder=run/model/'groups'/page/arm/gid
                    final=read(folder/'FINAL.json');first=read(folder/'FIRST.json')
                    reject=gid in expected_reject and final.get('correction_attempted') and final.get('correction_valid')
                    assert bool(reject)==(gid in actual)
                    if reject:
                        change=actual[gid];archive=folder/'MODEL_CORRECTION_ACCEPTED_STRUCTURALLY.json';old=read(archive)
                        assert change['new_source_line_keys']==expected_reject[gid]==final['rejected_new_source_line_keys']
                        assert sha(archive)==change['archive_sha256']==final['model_candidate_sha256']
                        assert final['canonical']==first['canonical'] and final['payload']==first['payload']
                        assert final['physical_calls']==old['physical_calls'] and final['visual_candidate_retained'] is False
                        assert old['correction_attempted'] and old['correction_valid']
                    else:
                        assert not (folder/'MODEL_CORRECTION_ACCEPTED_STRUCTURALLY.json').exists()
                guards.append(dict(model=model,page=page,arm=arm,changes=guard['changes'],receipt=str(receipt),receipt_sha256=sha(receipt)))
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
            pages=[p for p in pages if p in pilot_pages]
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
    save(output, dict(status='passed', auditor={str(Path(__file__).resolve()):sha(__file__)}, run=str(run), summary=str(summary), summary_sha256=sha(summary),
        protocol_sha256=sha(run/'PROTOCOL.json'),development_plan=str(plan),development_plan_sha256=sha(plan),
        all_generation_bindings_unchanged=True,planned_page_stage_cells=len(expected),
        observed_page_stage_cells=len(actual), render_statuses=dict(Counter(r['render_status'] for r in report['rows'])),
        metric_names=sorted(metric_names or []), all_successful_images_bound=True,
        all_successful_metrics_complete=not unavailable_metrics, unavailable_metrics=unavailable_metrics,
        metric_protocols_verified={f:sha(f) for f in origins}, metric_input_files_verified=len(verified_hashes),
        held_out=False,guards=guards,guard_decisions_verified=True,
        group_statistics=group_stats, groups=group_rows,
        interpretation='Only the predeclared three development pages are evaluated here. Remaining17 are intentionally unrun until the gate passes. Same source-only guard both arms; no image-score output selection; no all20 or held-out result claim.'))
    print(dict(status='passed', cells=len(actual),guard_pages=len(guards),guard_rejections=sum(len(g['changes']) for g in guards)))



if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('summary', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    audit(args.run.resolve(), args.summary.resolve(), args.output.resolve())
