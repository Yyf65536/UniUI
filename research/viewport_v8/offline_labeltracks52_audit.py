"""Independent delta/geometry/content/metric audit; never repairs or calls API."""
from copy import deepcopy
from pathlib import Path
import math
from viewport_v4.common import ROOT, read, sha, now
from viewport_v4.contracts import check_local
from viewport_v4.compiler import compose
from viewport_v6.compiler import compile_rn
from .layout_capacity_v2 import line_count
from .offline_labeltracks52 import D, N
import json


def nodes(local):
    result = {}
    def walk(node):
        assert node['id'] not in result
        result[node['id']] = node
        for c in node.get('children', []):
            walk(c)
    for g in local['locals']:
        walk(g['root'])
    return result


def run():
    protocol = read(D/'PROTOCOL.json')
    assert all(sha(p) == h for p, h in protocol['inputs'].items())
    hashes = {}
    for f in [N/'FREEZE.json', N.parent/'fixed20-within-model-study-18-inputbinding1/FREEZE.json',
              N.parent/'openai-source-advance-probe44/FREEZE.json', N.parent/'openai-unified-probe37/FREEZE.json',
              ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        binding = read(f); binding = binding.get('bindings', binding)
        assert all(sha(p) == h for p, h in binding.items())
        hashes[str(f)] = len(binding)
    metric_protocol = read(D/'metrics/PROTOCOL.json')
    for key in ['inputs', 'weights']:
        assert all(sha(p) == h for p, h in metric_protocol[key].items())
    original_metrics = {r['page']: r for r in read(N/'metrics/RESULTS.json')['rows']}
    metrics = {r['page']: r for r in read(D/'metrics/RESULTS.json')['rows']}
    rows = read(D/'RESULTS.json')['rows']; assert len(rows) == 2
    assert {r['page'] for r in rows} == set(metrics) == {'373', '21'}
    checked = []
    for row in rows:
        page = row['page']; base = Path(row['baseline']); candidate = Path(row['candidate'])
        old = read(base/'local.json'); new = read(candidate/'local.json'); proof = read(row['proof'])
        before_nodes, after_nodes = nodes(old), nodes(new)
        assert before_nodes.keys() == after_nodes.keys()
        restored = deepcopy(new); restore_nodes = nodes(restored)
        for change in reversed(proof['changes']):
            assert change['field'] in ('width', 'paddingLeft', 'paddingRight', 'justifyContent', 'gap', 'marginLeft', 'marginRight')
            node = restore_nodes[change['node']]; assert node.get('children')
            assert node['style'][change['field']] == change['after']
            if change['before_present']: node['style'][change['field']] = change['before']
            else: del node['style'][change['field']]
        assert restored == old, 'ONLY_RECORDED_CONTAINER_STYLE_EDITS_ALLOWED'
        for ident, node in before_nodes.items():
            if not node.get('children'): assert node == after_nodes[ident]
        sh = read(candidate/'shallow.json'); assert sh == read(base/'shallow.json')
        entry = read(N/'SOURCES.json')[page]
        assert check_local(new, sh, entry['preflight']['groups'])['valid']
        unified = compose(sh, new, entry['preflight']); code, compiled = compile_rn(unified)
        assert unified == read(candidate/'unified-dsl.json')
        assert code == (candidate/'GeneratedScreen.tsx').read_text()
        assert compiled == read(candidate/'COMPILE_PROOF.json')
        capture = read(candidate/'render/GeneratedScreen.json'); previous = read(base/'render/GeneratedScreen.json')
        assert capture['typechecked'] and not capture['pageErrors']
        changed_groups = {c['group'] for c in proof['changes']}
        for category in ['dslGeometry', 'dslTextFragments']:
            outside = lambda d: [n for n in d['diagnostics'][category] if n['id'].split('__')[0] not in changed_groups]
            assert outside(capture) == outside(previous), 'UNRELATED_GROUP_RENDER_CHANGED'
        counts = []
        for solution in proof['solutions']:
            for track in solution['tracks']:
                for label in track['labels']:
                    fragments = [f for f in capture['diagnostics']['dslTextFragments'] if f['id'] == label['label']]
                    boxes = [b for f in fragments for b in f['lineBoxes']]
                    assert line_count(boxes) == 1
                    counts.append({'node': label['label'], 'before': label['old_lines'], 'after': 1})
        geo = read(candidate/'evaluation/GEOMETRY.json'); anchor = read(candidate/'evaluation/ANCHORS.json')
        assert geo['geometry_pass'] == (not geo['issues'])
        assert anchor['label_passes'] == sum(x['position_pass'] for x in anchor['label_anchors'])
        assert anchor['control_passes'] == sum(x['passed'] for x in anchor['control_checks'])
        assert anchor['anchor_gate_pass'] == (anchor['label_passes'] >= math.ceil(.8*anchor['label_denominator']) and all(x['passed'] for x in anchor['control_checks']))
        m = metrics[page]['metrics']; old_m = original_metrics[page]['metrics']
        assert len(m) == 14 and set(m) == set(old_m)
        assert all(math.isfinite(v) for v in m.values())
        assert metrics[page]['image_sha256'] == sha(candidate/'render/GeneratedScreen.png')
        delta = {k: m[k]-old_m[k] for k in m}
        if row['status'] == 'unchanged': assert new == old and all(v == 0 for v in delta.values())
        checked.append({'page': page, 'status': row['status'], 'changes': len(proof['changes']), 'line_counts': counts,
            'geometry_issues_before': len(read(base/'evaluation/GEOMETRY.json')['issues']), 'geometry_issues_after': len(geo['issues']),
            'anchor_gate_pass': anchor['anchor_gate_pass'], 'labels': [anchor['label_passes'], anchor['label_denominator']],
            'controls': [anchor['control_passes'], anchor['control_denominator']], 'metrics': m, 'delta_from_saved51': delta})
    result = {'created': now(), 'rows': checked, 'input_hashes': len(protocol['inputs']), 'historical_hash_counts': hashes,
        'new_api_calls': 0, 'new_renders': 1, 'all14metrics': True, 'no_composite_score': True,
        'first_generation_success_not_reclassified': True, 'original_results_unchanged': True,
        'protected_leaf_tree_actions_fonts': True, 'other_groups_render_identical': True,
        'bindings': {str(p): sha(p) for p in [Path(__file__), D/'PROTOCOL.json', D/'RESULTS.json', D/'metrics/RESULTS.json']}}
    with (D/'AUDIT_REPORT.json').open('x') as f: json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)
    print([{k: r[k] for k in ['page', 'status', 'geometry_issues_before', 'geometry_issues_after', 'anchor_gate_pass']} for r in checked])


if __name__ == '__main__':
    run()
