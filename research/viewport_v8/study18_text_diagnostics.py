"""Read-only text-position diagnostics from completed study render captures.

No model request, render, code execution or mutation of the formal matrix.
Control instrumentation is absent in these captures: control/method acceptance
is deliberately pending, not inferred from label checks or geometry passes.
"""
import statistics
from pathlib import Path

from viewport_v4.common import read, save, sha, now
from .landmarks import evaluate
from .study20_v2 import N


def collect():
    sources = read(N / 'SOURCES.json')
    gold = read(N / 'SOURCE_GOLD.json')
    matrix = read(N / 'MATRIX.json')
    protocol = read(N / 'PROTOCOL.json')
    frozen = read(N / 'FREEZE.json')
    assert sha(N / 'FREEZE.json') == protocol['freeze_sha256']
    assert all(sha(path) == digest for path, digest in frozen.items())
    rows = []
    cache = {}
    for cell in matrix:
        if not cell.get('render_folder'):
            continue
        folder = Path(cell['render_folder'])
        capture = folder / 'render/GeneratedScreen.json'
        image = folder / 'render/GeneratedScreen.png'
        if not capture.exists() or not image.exists():
            continue
        page = cell['page']
        digest = sha(capture)
        key = (page, digest)
        if key not in cache:
            rendered = read(capture)
            assert rendered['typechecked'] is True
            assert sha(gold['pages'][page]['reference']) == gold['pages'][page]['reference_sha256']
            assert sha(gold['pages'][page]['ocr_path']) == gold['pages'][page]['ocr_sha256']
            result = evaluate(sources[page], gold['pages'][page], rendered, {'nodes': []})
            cache[key] = {
                'label_anchors': result['label_anchors'],
                'label_passes': result['label_passes'],
                'label_denominator': result['label_denominator'],
                'full_ocr': result['full_ocr'],
            }
        rows.append({
            'model': cell['model'], 'page': page, 'arm': cell['arm'],
            'render_folder': str(folder), 'capture_sha256': digest,
            'image_sha256': sha(image), 'geometry_pass': cell.get('geometry_pass'),
            'control_checks': None, 'strict_pass': None,
            'control_status': 'pending_shared_instrumented_capture',
            **cache[key],
        })
    index = {(r['model'], r['page'], r['arm']): r for r in rows}
    paired = []
    for model in protocol['models']:
        for page in protocol['pages']:
            full = index.get((model, page, 'full'))
            raw = index.get((model, page, 'raw'))
            if full is None or raw is None:
                continue
            def matched(row):
                return {(x['group'], x['source_ocr_id']): x for x in row['full_ocr']['rows']
                        if x['status'] == 'matched'}
            a, b = matched(full), matched(raw)
            common = sorted(a.keys() & b.keys())
            comparisons = [{
                'group': key[0], 'source_ocr_id': key[1], 'text': a[key]['text'],
                'source_box': a[key]['source_box'],
                'raw_box': b[key]['actual_box'], 'full_box': a[key]['actual_box'],
                'raw_center_distance_px': b[key]['center_distance_px'],
                'full_center_distance_px': a[key]['center_distance_px'],
                'center_distance_delta_px': a[key]['center_distance_px'] - b[key]['center_distance_px'],
                'raw_position_pass': b[key]['position_pass'],
                'full_position_pass': a[key]['position_pass'],
            } for key in common]
            paired.append({
                'model': model, 'page': page, 'comparison': 'full_minus_raw',
                'common_exact_text_spans_n': len(common), 'rows': comparisons,
                'mean_center_distance_delta_px': statistics.mean(
                    x['center_distance_delta_px'] for x in comparisons) if comparisons else None,
                'raw_position_pass_n': sum(x['raw_position_pass'] for x in comparisons),
                'full_position_pass_n': sum(x['full_position_pass'] for x in comparisons),
            })
    return {
        'created': now(), 'study': str(N), 'protocol_sha256': sha(N / 'PROTOCOL.json'),
        'implementation_sha256': sha(__file__), 'rows': rows, 'paired_same_text_spans': paired,
        'source_and_implementation_bindings_verified': True,
        'new_api_calls': 0, 'new_renders': 0, 'formal_matrix_modified': False,
        'used_for_candidate_selection': False,
        'limits': [
            'Partial live snapshot, not final study statistics.',
            'Exact unique text spans only; unmatched is not proof of missing content.',
            'Controls and overall strict acceptance require common instrumented capture.',
            'These diagnostics retain the original 8px center and 12px edge thresholds.',
        ],
    }


if __name__ == '__main__':
    result = collect()
    folder = N / 'text-diagnostic-snapshots'
    folder.mkdir(exist_ok=True)
    path = folder / (result['created'].replace(':', '-') + '.json')
    assert not path.exists()
    save(path, result)
    print('Saved', path)
    for row in result['paired_same_text_spans']:
        print({k: v for k, v in row.items() if k != 'rows'})
