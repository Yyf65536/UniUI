"""Measure saved text capacity and sibling tracks; no layout or API changes.

Blank horizontal space is an observation, never authorization to consume a
source gutter. Every proposed width repair still needs source and render proof.
"""
from pathlib import Path
from collections import Counter
import json, math, subprocess, re
from viewport_v4.common import ROOT, read, sha, now
from viewport_v4.live import ocr_evidence
from .text_layout_feedback_v1 import diagnose
from .text_advance_capacity_v1 import classify

OUT = ROOT / 'outputs/viewport-v8-repair-ablation-20261105'
D = OUT / 'offline-branch-capacity46'
OLD = OUT / 'fixed20-within-model-study-18-inputbinding1'
NODE = '$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node'


def save(path, value):
    with path.open('x') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)


def run():
    D.mkdir(exist_ok=False)
    rows = read(OUT / 'offline-column-spacing45/RESULTS.json')['rows']
    assert len(rows) == 84
    sources = read(OLD / 'SOURCES.json')
    impl = ROOT / 'research/viewport_v8/measure_text_advance_v1.cjs'
    paths = [Path(__file__), impl, OLD / 'SOURCES.json',
             OUT / 'offline-column-spacing45/RESULTS.json',
             ROOT / 'research/viewport_v8/text_layout_feedback_v1.py',
             ROOT / 'research/viewport_v8/text_advance_capacity_v1.py',
             ROOT / 'research/viewport_v8/source_context_binding_v1.py']
    inputs = {str(p): sha(p) for p in paths}
    tasks, cells, refs = [], [], []
    for row in rows:
        cell = {k: row[k] for k in ('model', 'page', 'arm')}
        cell.update(status=row['status'], observations=[])
        cells.append(cell)
        if row['status'] == 'unavailable':
            continue
        # Use saved pre45 baselines throughout; don't mix repaired and raw input.
        folder = Path(row['baseline'])
        files = [folder / 'local.json', folder / 'render/GeneratedScreen.json', folder / 'STRONG_GATE.json']
        inputs.update({str(p): sha(p) for p in files})
        local, capture, gate = (read(p) for p in files)
        entry = sources[row['page']]
        diagnostic = diagnose(local, capture, gate, ocr_evidence(entry))
        geo = {x['id']: x for x in capture['diagnostics']['dslGeometry']}
        nodes, parents = {}, {}
        def visit(node, parent):
            assert node['id'] not in nodes
            nodes[node['id']] = node
            parents[node['id']] = parent
            for child in node.get('children', []):
                visit(child, node['id'])
        for group in local['locals']:
            visit(group['root'], None)
        widths = {g['id']: g['box'][2] - g['box'][0] for g in entry['preflight']['groups']}
        cell['text_status_counts'] = dict(Counter(t['status'] for t in diagnostic['text_nodes']))
        for text in diagnostic['text_nodes']:
            if text['status'] != 'measured':
                continue
            style = text['requested_style']
            css = text['rendered']['css']
            assert isinstance(style.get('fontSize'), (int, float))
            width = float(css['width'].removesuffix('px'))
            content = width - style.get('paddingLeft', 0) - style.get('paddingRight', 0) - 2 * style.get('borderWidth', 0)
            source_lines = [{'kind': 'source', 'source_ocr_id': s['source_ocr_id'],
                             'text': s['text'], 'source_box': s['canonical_box']}
                            for s in text['source_lines'] if s['text'].strip()]
            authored = [{'kind': 'authored', 'text': s} for s in text['text'].splitlines() if s.strip()]
            ident = str(len(tasks))
            tasks.append({'id': ident, 'style': style, 'lines': source_lines + authored})
            exact = lambda s: re.sub(r'\s+', '', s)
            observation = {'node': text['node'], 'group': text['group'], 'measurement_id': ident,
                           'text': text['text'], 'source_text_exact': exact(''.join(s['text'] for s in source_lines)) == exact(text['text']),
                           'content_width': content, 'group_width': widths[text['group']],
                           'source_lines': text['source_observed_lines'], 'render_lines': text['rendered_observed_lines'],
                           'extra_lines': text['extra_lines'], 'accepted_style': style,
                           'rendered_line_boxes': text['rendered_line_boxes'],
                           'requested_vs_computed_match': text['requested_vs_computed_match'],
                           'ancestor_tracks': text['ancestor_tracks'], 'nearest_row': None}
            child = text['node']
            while parents[child] is not None:
                parent = nodes[parents[child]]
                if parent['kind'] == 'row' or (parent['kind'] == 'button' and parent.get('layout') == 'row'):
                    siblings = parent.get('children', [])
                    tracks = [{'node': n['id'], 'kind': n['kind'], 'style': n.get('style', {}),
                               'box': geo[n['id']]['box'] if n['id'] in geo else None} for n in siblings]
                    observation['nearest_row'] = {'parent': parent['id'], 'branch': child,
                                                  'parent_style': parent.get('style', {}),
                                                  'parent_box': geo[parent['id']]['box'] if parent['id'] in geo else None,
                                                  'tracks': tracks, 'gaps': []}
                    for a, b in zip(tracks, tracks[1:]):
                        if a['box'] and b['box']:
                            observation['nearest_row']['gaps'].append({'left': a['node'], 'right': b['node'],
                                'signed_gap': b['box'][0] - a['box'][2], 'safe_to_consume': None})
                    break
                child = parent['id']
            cell['observations'].append(observation)
            refs.append(observation)
    save(D / 'PROTOCOL.json', {'created': now(), 'cells': 84, 'inputs': inputs,
         'new_api_calls': 0, 'screen_rerenders': 0, 'styles_or_content_changed': False,
         'scope': 'Every available saved pre45 baseline; intrinsic widths at accepted fonts, no source font inference or score selection.',
         'acceptance_unchanged': True, 'positive_gaps_are_not_repair_permission': True})
    save(D / 'MEASUREMENT_INPUTS.json', tasks)
    result = subprocess.run([NODE, str(impl), str(D / 'MEASUREMENT_INPUTS.json'), str(D / 'MEASUREMENTS.json')],
                            cwd=ROOT, capture_output=True, text=True, timeout=90)
    (D / 'process.txt').write_text(result.stdout + result.stderr)
    assert result.returncode == 0, 'MEASUREMENT_FAILED'
    measured = read(D / 'MEASUREMENTS.json')
    assert measured['network_attempts'] == 0 and len(measured['rows']) == len(refs)
    for o, m in zip(refs, measured['rows']):
        assert o['measurement_id'] == m['id']
        o['computed'] = m['computed']
        o['line_advances'] = m['lines']
        for line in m['lines']:
            assert math.isfinite(line['advance'])
            line['width_shortfall'] = line['advance'] - o['content_width']
            line['classification'] = classify(advance=line['advance'], content_width=o['content_width'],
                group_width=o['group_width'], source_text_exact=o['source_text_exact'], observed_extra_lines=(o['extra_lines'] or 0) > 0)
    witnesses = [{k: c[k] for k in ('model', 'page', 'arm')} | o for c in cells
                 for o in c['observations'] if (o['extra_lines'] or 0) > 0]
    assert all(sha(f) == h for f, h in inputs.items())
    save(D / 'RESULTS.json', {'created': now(), 'cells': cells, 'wrapped_witnesses': witnesses,
         'measured_text_nodes': len(refs), 'new_api_calls': 0, 'screen_rerenders': 0,
         'styles_or_content_changed': False, 'inputs_unchanged': True,
         'limitations': 'Source OCR is not an exact font label. Width shortage and sibling gaps are diagnostic only. No tested layout change, pass-rate improvement or model/compiler causal conclusion.'})
    print(json.dumps({'cells': len(cells), 'measured_text_nodes': len(refs), 'wrapped_witnesses': len(witnesses)}))


if __name__ == '__main__':
    run()
