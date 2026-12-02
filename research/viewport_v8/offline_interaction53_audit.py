"""Independent parent-map reconstruction of all86 diagnostic cells."""
from collections import Counter
from pathlib import Path
from viewport_v4.common import read, sha, now
from .offline_interaction53 import D, OLD, OUT
import json


def run():
    protocol = read(D/'PROTOCOL.json'); result = read(D/'RESULTS.json')
    assert all(sha(p) == h for p, h in protocol['inputs'].items())
    for path, count in result['historical_hash_counts'].items():
        bindings = read(path); bindings = bindings.get('bindings', bindings)
        assert count == len(bindings) and all(sha(p) == h for p, h in bindings.items())
    reconstructed = Counter(); checks = []; summary = {}
    for row in result['rows']:
        key = row['model']+'/'+row['arm']; s = summary.setdefault(key, Counter()); s['planned'] += 1
        if not row.get('render_folder'):
            assert row['diagnostic'] is None and row['status'] == 'unavailable_no_render'
            s['unavailable'] += 1; continue
        local = read(Path(row['render_folder'])/'local.json'); parent = {}; nodes = {}
        for group in local['locals']:
            stack = [(group['root'], None)]
            while stack:
                node, previous = stack.pop(); assert node['id'] not in nodes
                nodes[node['id']] = node; parent[node['id']] = previous
                stack += [(c, node['id']) for c in node.get('children', [])]
        pressables = {ident for ident, node in nodes.items() if node['kind'] in ('button', 'checkbox')}
        ancestry = {}
        for ident in nodes:
            path = []; previous = parent[ident]
            while previous is not None:
                if previous in pressables: path.append(previous)
                previous = parent[previous]
            ancestry[ident] = list(reversed(path))
        nested = {ident: ancestry[ident] for ident in pressables if ancestry[ident]}
        labels = {ident: ancestry[ident] for ident, node in nodes.items() if node['kind'] == 'text' and len(ancestry[ident]) > 1}
        reported = row['diagnostic']
        assert nested == {x['child']['id']: [a['id'] for a in x['ancestors']] for x in reported['nested_surfaces']}
        assert labels == {x['node']: [a['id'] for a in x['owners']] for x in reported['multiply_owned_labels']}
        assert reported['exclusive_pressable_ownership'] == (not nested)
        s['evaluable_saved'] += 1; s['cells_with_nested_actions'] += bool(nested)
        s['nested_surfaces'] += len(nested); s['multiply_owned_labels'] += len(labels)
        reconstructed['cells'] += 1; reconstructed['nodes'] += len(nodes)
        checks.append({'model': row['model'], 'page': row['page'], 'arm': row['arm'],
                       'nodes_checked': len(nodes), 'nested_pairs': len(nested)})
    assert summary == result['summary'] and len(result['rows']) == 86
    planned = {(m, p) for p in read(OLD/'SOURCES.json') for m in ('glm-5.3-flash', 'deepseek-v4.1-flash', 'gpt-5.6-terra')}
    checks60 = result['unsent_transport_checks']; assert len(checks60) == len(planned) == 60
    assert {(r['model'], r['page']) for r in checks60} == planned
    assert all(r['only_ownership_instruction_added'] and not r['request_sent'] for r in checks60)
    stages = result['saved51_local_stages']; assert len(stages) == 7
    assert all(r['old_pipeline_valid'] for r in stages)
    assert sum(not r['prospective_pipeline_valid'] for r in stages) == 2
    assert all(r['prospective_pipeline_valid'] == (not r['issues']) for r in stages)
    for row in stages:
        raw = read(OUT/'openai-source-brackets-probe51'/('page-'+row['page'])/row['stage']/'v1.DIAGNOSTICS.json')
        assert raw['pipeline_valid']
        for error in row['issues']:
            assert error['code'] == 'NESTED_ACTION_SURFACE' and error['path'].endswith('/parent')
    report = {'created': now(), 'status': 'offline_interaction53_verified', 'reconstructed': dict(reconstructed),
        'cells': 86, 'unavailable': 86-reconstructed['cells'], 'per_model_arm': summary,
        'saved51_local_stages_old_accepted': 7, 'prospective_rejected': 2,
        'actual_unsent_transport_checks': 60, 'new_api_calls': 0, 'new_renders': 0,
        'no_new_model_success_claim': True, 'historical_acceptance_unchanged': True,
        'check_receipts': checks, 'bindings': {str(p): sha(p) for p in [Path(__file__), D/'PROTOCOL.json', D/'RESULTS.json']}}
    with (D/'AUDIT_REPORT.json').open('x') as f: json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
    print(dict(reconstructed), 'all86cells accounted; no new model calls')


if __name__ == '__main__':
    run()
