"""Independent arithmetic and saved-runtime parity for capacity46.

A single line's two edges cannot both lie within12px of a source box if
its unchanged-font advance exceeds that box's width by more than24px.
This is a necessary condition only, conditional on exact source binding and
preserving the source's single-line layout. It does not identify source fonts.
"""
from collections import Counter
import math
from viewport_v4.common import ROOT, read, sha, now
from .offline_branch_capacity46 import D, OUT, OLD, save


def run():
    p, r = read(D / 'PROTOCOL.json'), read(D / 'RESULTS.json')
    assert all(sha(f) == h for f, h in p['inputs'].items())
    assert len(r['cells']) == 84
    protocol = read(OLD / 'PROTOCOL.json')
    expected = {(m, page, arm) for m in protocol['models'] for page in protocol['pages'] for arm in ('raw', 'full')}
    expected |= {('gpt-5.6-terra', page, arm) for page in ('373', '21') for arm in ('probe37_initial', 'probe44_initial')}
    assert {(c['model'], c['page'], c['arm']) for c in r['cells']} == expected
    assert Counter(c['status'] for c in r['cells']) == {'unchanged': 73, 'changed_rendered': 7, 'unavailable': 4}
    prior = read(OUT / 'offline-text-advance41/RESULTS.json')
    old = {(c['model'], c['page'], c['arm'], o['node']): o for c in prior['cells'] for o in c['observations']}
    parity = []
    for c in r['cells']:
        for o in c['observations']:
            key = (c['model'], c['page'], c['arm'], o['node'])
            if key not in old:
                assert c['arm'] == 'probe44_initial'
                continue
            a = old[key]
            assert all(a[k] == o[k] for k in ('content_width', 'group_width', 'source_text_exact', 'source_lines',
                                             'render_lines', 'extra_lines', 'accepted_style', 'computed'))
            x = [(s['kind'], s['text'], s['advance']) for s in a['line_advances']]
            y = [(s['kind'], s['text'], s['advance']) for s in o['line_advances']]
            assert x == y
            parity.append(key)
    assert len(parity) == len(old) == 2308
    receipts = []
    for w in r['wrapped_witnesses']:
        source = [s for s in w['line_advances'] if s['kind'] == 'source']
        receipt = {k: w[k] for k in ('model', 'page', 'arm', 'node', 'text', 'extra_lines', 'content_width', 'group_width')}
        receipt['source_single_line_width_check'] = None
        if w['source_text_exact'] and w['source_lines'] == 1 and len(source) == 1:
            s = source[0]
            width = s['source_box'][2] - s['source_box'][0]
            advance = s['advance']
            assert width > 0 and math.isfinite(advance)
            receipt['source_single_line_width_check'] = {
                'source_box': s['source_box'], 'source_width': width, 'accepted_font_advance': advance,
                'current_track_shortfall': advance - w['content_width'],
                'best_possible_max_horizontal_edge_error': abs(advance - width) / 2,
                'exceeds_unchanged_12px_edge_gate_even_if_centered': abs(advance - width) / 2 > 12,
                'conditional_on': 'Exact OCR text binding; source and target both one line; unchanged accepted font/runtime. Necessary only, not sufficient acceptance.',
                'source_font_inferred': False}
        receipt['nearest_row'] = w['nearest_row']
        receipts.append(receipt)
    frozen = {}
    for f in [OLD / 'FREEZE.json', OUT / 'openai-unified-probe37/FREEZE.json',
              OUT / 'openai-source-advance-probe44/FREEZE.json',
              ROOT / 'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        b = read(f); b = b.get('bindings', b)
        assert all(sha(k) == v for k, v in b.items())
        frozen[str(f)] = len(b)
    save(D / 'AUDIT_REPORT.json', {'created': now(), 'cells': 84, 'available_cells': 80, 'unavailable_cells': 4,
        'measured_text_nodes': r['measured_text_nodes'], 'wrapped_witnesses': len(receipts),
        'prior41_exact_measurement_parity_nodes': len(parity), 'checks': receipts,
        'historical_hash_counts': frozen, 'new_api_calls': 0, 'screen_rerenders': 0,
        'acceptance_unchanged': True, 'no_repair_or_success_claim': True,
        'implementation_sha256': sha(__file__)})
    print({'parity_nodes': len(parity), 'wrapped_witnesses': len(receipts), 'historical_hashes': sum(frozen.values())})


if __name__ == '__main__':
    run()
