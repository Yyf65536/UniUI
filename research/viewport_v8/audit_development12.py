"""Read-only audit of the two completed coordinate-adapter probes."""
import json
from collections import Counter
from pathlib import Path
from viewport_v4.common import read, save, sha, now
from .replay import OUT


def audit(model):
    n = OUT / ('full-page-development-12-' + model)
    protocol = read(n / 'PROTOCOL.json')
    assert sha(n / 'FREEZE.json') == protocol['freeze_sha256']
    assert all(sha(p) == h for p, h in read(n / 'FREEZE.json').items())
    assert read(n / 'PROGRESS.json')['status'] == 'completed_pending_review'
    starts, ends = {}, {}
    for line in (n / 'requests.jsonl').read_text().splitlines():
        event = json.loads(line); rid = event['request_id']
        if event['event'] == 'started':
            assert rid not in starts
            starts[rid] = event
            request = read(event['request_file'])
            assert request['model'] == model and request['sdk_retries'] == 0
            assert request['max_output_tokens'] == 16384
            assert request['endpoint'] == 'https://gateway.example.invalid/v1/chat/completions'
            assert request['body_sha256'] == event['body_sha256']
            assert all(sha(x['path']) == x['sha256'] for x in request['images'])
        else:
            assert rid in starts and rid not in ends
            ends[rid] = event
            if event['event'] == 'completed':
                raw = read(event['response_file'])
                allowed = [model] if model.startswith('glm') else [model, 'deepseek/deepseek-flash', 'deepseek-flash']
                assert raw['model'] == event['response_model'] and raw['model'] in allowed
    assert starts.keys() == ends.keys() and len(starts) <= protocol['physical_cap']
    page = read(n / 'page-177/RESULT.json')
    stages = []
    for name in ('shallow-01', 'local-01', 'local-02', 'local-03'):
        initial = read(n / 'page-177' / name / 'v1.DIAGNOSTICS.json')
        accepted = read(n / 'page-177' / name / 'ACCEPTED.json')
        assert accepted['attempt'] in (1, 2)
        stages.append({'stage': name, 'raw_first': initial['raw_wire_valid'],
                       'pipeline_first': initial['pipeline_valid'],
                       'accepted_attempt': accepted['attempt'], 'initial_issues': initial['issues']})
    assert page['first_pipeline_contract'] == all(s['pipeline_first'] for s in stages)
    assert page['first_raw_wire_schema'] == all(s['raw_first'] for s in stages)
    for key in ('first_folder', 'final_folder'):
        folder = Path(page[key])
        render = read(folder / 'render/GeneratedScreen.json')
        assert render['typechecked'] and not render['pageErrors']
        assert read(folder / 'STRONG_GATE.json')['tolerance_pixels'] == 1
    common = OUT / ('common-evaluation-12-' + model)
    evaluation = read(common / 'RESULT.json'); anchors = read(common / 'ANCHORS.json')
    assert read(common / 'PIXEL_PARITY.json')['same_rgb_pixels']
    report = {'created': now(), 'model': model, 'page': '177', 'planned_page_denominator': 1,
              'scope': 'one historical development page; not20-page success rate or causal comparison',
              'physical_started': len(starts), 'physical_completed': sum(e['event'] == 'completed' for e in ends.values()),
              'physical_failed': sum(e['event'] == 'failed' for e in ends.values()), 'open_requests': 0,
              'response_models': dict(Counter(e.get('response_model') for e in ends.values())),
              'initial_stages': stages, 'stage_denominator': 4,
              'initial_raw_valid_stages': sum(s['raw_first'] for s in stages),
              'initial_pipeline_valid_stages': sum(s['pipeline_first'] for s in stages),
              'structural_corrections': sum(s['accepted_attempt'] == 2 for s in stages),
              'first_generation_pipeline': page['first_pipeline_contract'],
              'first_generation_geometry': page['first_pipeline_contract'] and page['first_geometry']['geometry_check_passed'],
              'first_renderable_geometry': page['first_geometry']['geometry_check_passed'],
              'final_geometry': page['final_geometry']['geometry_check_passed'],
              'label_passes': evaluation['label_passes'], 'label_n': evaluation['label_n'],
              'control_passes': evaluation['control_passes'], 'control_n': evaluation['control_n'],
              'full_ocr': {k: v for k, v in anchors['full_ocr'].items() if k != 'rows'},
              'source_ink_and_dynamic_source_schema_used_online': False,
              'layout_success': False, 'scores': None, 'success_metric_mean': None, 'success_metric_n': 0,
              'all_bindings_unchanged': True, 'typechecked_and_pixel_parity': True}
    assert not (n / 'AUDIT_REPORT.json').exists()
    save(n / 'AUDIT_REPORT.json', report)
    return report


def ledger():
    starts, ends, duplicates = {}, {}, 0
    paths = sorted(OUT.glob('*/requests.jsonl'))
    for path in paths:
        for line in path.read_text().splitlines():
            event = json.loads(line); target = starts if event['event'] == 'started' else ends
            rid = event['request_id']
            if rid in target:
                assert target[rid] == event
                duplicates += 1
            else:
                target[rid] = event
    assert starts.keys() == ends.keys()
    result = {'created': now(), 'unique_physical_requests': len(starts),
              'completed': sum(e['event'] == 'completed' for e in ends.values()),
              'failed': sum(e['event'] == 'failed' for e in ends.values()), 'open_requests': 0,
              'by_requested_model': dict(Counter(e['model'] for e in starts.values())),
              'copied_prefix_events_deduplicated': duplicates,
              'ledger_files': {str(p): sha(p) for p in paths}, 'formal_study_calls': 0,
              'unknown_cost_not_imputed': True, 'scope': 'V8 only; original and V3-V7 are separate preserved ledgers'}
    assert not (OUT / 'LEDGER_AUDIT.v5.json').exists()
    save(OUT / 'LEDGER_AUDIT.v5.json', result)
    return result


if __name__ == '__main__':
    for model in ('glm-5.3-flash', 'deepseek-v4.1-flash'):
        report = audit(model)
        print(model, report['initial_pipeline_valid_stages'], '/4 first stages;', report['label_passes'], '/5 labels;',
              report['control_passes'], '/2 controls;', report['final_geometry'], 'geometry')
    print(ledger())
