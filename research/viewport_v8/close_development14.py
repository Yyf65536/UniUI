"""Audit fixed probes and preserve versioned continuation evidence."""
import json
from collections import Counter
from pathlib import Path
from viewport_v4.common import read, save, sha, now
from .replay import OUT


def run():
    reports = []
    for model in ('glm-5.3-flash', 'deepseek-v4.1-flash'):
        n = OUT / ('ink-stage-development-14-' + model)
        p = read(n / 'PROTOCOL.json'); result = read(n / 'RESULT.json')
        assert sha(n / 'FREEZE.json') == p['freeze_sha256']
        assert all(sha(path) == h for path, h in read(n / 'FREEZE.json').items())
        assert read(n / 'PROGRESS.json')['status'] == 'completed_pending_review'
        events = [json.loads(line) for line in (n / 'requests.jsonl').read_text().splitlines()]
        starts = {e['request_id']: e for e in events if e['event'] == 'started'}
        ends = {e['request_id']: e for e in events if e['event'] != 'started'}
        assert len(events) == len(starts)+len(ends) and starts.keys() == ends.keys()
        assert len(starts) <= p['physical_cap']
        for e in starts.values():
            q = read(e['request_file'])
            assert q['model'] == model and q['sdk_retries'] == 0 and q['max_output_tokens'] == 16384
            assert q['endpoint'] == 'https://gateway.example.invalid/v1/chat/completions'
            assert q['body_sha256'] == e['body_sha256']
            assert all(sha(im['path']) == im['sha256'] for im in q['images'])
        for e in ends.values():
            assert e['event'] == 'completed'
            raw = read(e['response_file'])
            assert raw['model'] == e['response_model']
            assert raw['model'] in ([model] if model.startswith('glm') else [model, 'deepseek/deepseek-flash', 'deepseek-flash'])
        report = {'created': now(), 'model': model, 'page': '177', 'groups': p['groups'],
                  'initial_batch_denominator': 1, 'physical_started': len(starts), 'physical_completed': len(ends),
                  'open_requests': 0, 'source_implementation_request_image_bindings_unchanged': True,
                  'response_models': [e['response_model'] for e in ends.values()],
                  'raw_schema_valid': result['raw_wire_valid'], 'pipeline_valid': result['pipeline_valid'],
                  'structural_corrections': 0, 'new_whole_page_first_generation': False,
                  'formal_study_sample': False, 'scores': None,
                  'source_inputs': 'source3 with measured raster ink and per-root source schema',
                  'no_posthoc_font_reduction': True}
        if result['pipeline_valid']:
            final = Path(result['final_folder']); render = read(final / 'render/GeneratedScreen.json')
            assert render['typechecked'] and not render['pageErrors']
            assert read(final / 'STRONG_GATE.json')['tolerance_pixels'] == 1
            evaluation = OUT / ('common-evaluation-14-' + model)
            common = read(evaluation / 'RESULT.json'); anchors = read(evaluation / 'ANCHORS.json')
            assert read(evaluation / 'PIXEL_PARITY.json')['same_rgb_pixels']
            assert result['unchanged_other_group_count'] == 5
            report.update(hybrid_geometry=common['geometry_pass'], label_passes=common['label_passes'],
                          label_n=common['label_n'], control_passes=common['control_passes'], control_n=common['control_n'],
                          anchor_gate_pass=common['anchor_gate_pass'],
                          full_ocr={k: v for k, v in anchors['full_ocr'].items() if k != 'rows'},
                          source_notice_position_still_failed=True, whole_page_stability_claimed=False)
        else:
            report['issues'] = read(n / 'DIAGNOSTICS.json')['issues']
        assert not (n / 'AUDIT_REPORT.json').exists()
        save(n / 'AUDIT_REPORT.json', report); reports.append(report)

    starts, ends, duplicates = {}, {}, 0
    ledgers = sorted(OUT.glob('*/requests.jsonl'))
    for path in ledgers:
        for line in path.read_text().splitlines():
            e = json.loads(line); target = starts if e['event'] == 'started' else ends
            if e['request_id'] in target:
                assert target[e['request_id']] == e; duplicates += 1
            else:
                target[e['request_id']] = e
    assert starts.keys() == ends.keys()
    ledger = {'created': now(), 'unique_physical_requests': len(starts),
              'completed': sum(e['event'] == 'completed' for e in ends.values()),
              'failed': sum(e['event'] == 'failed' for e in ends.values()), 'open_requests': 0,
              'by_requested_model': dict(Counter(e['model'] for e in starts.values())),
              'copied_prefix_events_deduplicated': duplicates, 'formal_study_calls': 0,
              'unknown_cost_not_imputed': True, 'ledger_files': {str(p): sha(p) for p in ledgers}}
    assert not (OUT / 'LEDGER_AUDIT.v6.json').exists(); save(OUT / 'LEDGER_AUDIT.v6.json', ledger)

    prior = read(OUT / 'HISTORY_RECHECK.v4.json'); checked = {}
    for manifest, digest in prior['manifest_bindings'].items():
        assert sha(manifest) == digest
        for path, h in read(manifest).items():
            if isinstance(h, str) and len(h) == 64 and Path(path).is_absolute():
                if path in checked:
                    assert checked[path] == h
                checked[path] = h
    assert all(sha(p) == h for p, h in checked.items())
    freezes = list(OUT.glob('*/FREEZE.json'))
    assert all(sha(p) == h for freeze in freezes for p, h in read(freeze).items())
    history = {'created': now(), 'checked_files': len(checked), 'all_equal': True,
               'manifest_bindings': prior['manifest_bindings'], 'probe_freezes_checked': len(freezes),
               'rechecked_after_all_renderers_restored': True}
    assert not (OUT / 'HISTORY_RECHECK.v5.json').exists(); save(OUT / 'HISTORY_RECHECK.v5.json', history)
    print('V8 physical requests:', len(starts), 'closed; historical files:', len(checked), 'unchanged; probes:', len(freezes))
    print([(r['model'], r['pipeline_valid'], r.get('hybrid_geometry')) for r in reports])


if __name__ == '__main__':
    run()
