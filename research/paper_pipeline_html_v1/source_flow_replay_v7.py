"""Apply capacity-aware feedback to the same matched pages across providers."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from paper_pipeline_v1.clients import verify_release
from paper_source_flow_v1 import center_y, fragments, separators, vertical, width
from paper_source_flow_v2 import controls, typography
from paper_source_surfaces_v2 import repair as surfaces
from paper_visual_lines_v1 import measure as visual_lines
from paper_text_capacity_v1 import repair as text_capacity
from paper_source_feedback_guard_v1 import source_regressions
from paper_source_rectangles_v1 import observe
from uniui.fullpage_metrics import load_srgb
from viewport_v4.common import read, save, sha
from viewport_v8.source_layout import union

from .compiler import compile_html
from .feedback import HtmlEmitter
from .landmarks import lower_landmarks
from .matched_ten import SOURCE, common_paint, paint_html, render
from .overall_ten_feedback import paired
from .web_feedback import gate_inventory


def diagnostics(folder):
    return visual_lines(read(folder/'render/GeneratedScreen.json')['diagnostics'])


def validation(kind, before, after, proofs):
    boxes = {row['id']: row['box'] for row in after['dslGeometry']}
    first, last = fragments(before), fragments(after)
    if kind in ('separators', 'controls', 'surfaces'):
        return all(max(abs(a-b) for a, b in zip(boxes[p['node']], p['target'], strict=True)) <= 1
                   for p in proofs)
    if kind == 'text_capacity':
        return all(len(last.get(p['node'], [])) == 1
                   and max(abs(a-b) for a, b in zip(boxes[p['parent']], p['parent_box'], strict=True)) <= 1
                   and abs(last[p['node']][0][0]-p['source'][0]) <= 2 for p in proofs)
    if kind == 'vertical':
        heights = {key: height for p in proofs for key, height in p['child_heights'].items()}
        if any(abs(boxes[k][3] - boxes[k][1] - h) > 1 for k, h in heights.items()):
            return False
        anchors = {key: box for p in proofs for key, box in p['anchors'].items()}
        return (all(len(first[k]) == len(last.get(k, [])) for k in anchors)
                and sum(abs(center_y(union(first[k]))-center_y(b))
                        - abs(center_y(union(last[k]))-center_y(b)) for k, b in anchors.items()) > 1)
    if any(len(last.get(p['node'], [])) != len(p['target']) for p in proofs):
        return False
    return sum(abs(width(a)-width(b)) - abs(width(c)-width(b))
               for p in proofs for a, b, c in zip(first[p['node']], p['target'], last[p['node']], strict=True)) > 1


def feedback(folder, destination, entry, image, emit):
    shallow = read(folder/'shallow.json')
    history = []
    rules = (('surfaces', surfaces), ('text_capacity', text_capacity), ('vertical', vertical), ('typography', typography))
    for round_index, kind, rule in ((i, name, function) for i in (1, 2) for name, function in rules):
        local = read(folder/'local.json')
        before = diagnostics(folder)
        args = (observe(image),) if kind in ('separators', 'controls', 'surfaces') else ()
        revised, proofs = rule(local, entry, before, *args)
        if not proofs:
            continue
        after = emit(destination/f'{round_index}-{kind}', shallow, revised, entry)
        grouped = defaultdict(list)
        for proof in proofs:
            grouped[proof['group']].append(proof)
        new_issues = gate_inventory(after) - gate_inventory(folder)
        regressions = source_regressions(local, entry, before, diagnostics(after))
        approved = {gid for gid, rows in grouped.items()
                    if gid not in regressions and not any(issue[1] == gid for issue in new_issues)
                    and validation(kind, before, diagnostics(after), rows)}
        if approved and approved != grouped.keys():
            selected = dict(local, locals=[b if a['group_id'] in approved else a
                            for a, b in zip(local['locals'], revised['locals'], strict=True)])
            after = emit(destination/f'{round_index}-{kind}-accepted', shallow, selected, entry)
        if approved and (source_regressions(local, entry, before, diagnostics(after))
                         or gate_inventory(after)-gate_inventory(folder)
                         or any(not validation(kind, before, diagnostics(after), grouped[gid]) for gid in approved)):
            approved.clear()
        history.append(dict(round=round_index, kind=kind, proposals=proofs, accepted_groups=sorted(approved),
                            candidate=str(after), added_issues=list(new_issues.elements()), source_regressions=regressions))
        if approved:
            folder = after
    return folder, history


def run(previous, output, node, model):
    protocol = read(previous/'PROTOCOL.json')
    verify_release(protocol['release_manifest'], protocol['release_sha256'])
    assert all(sha(f) == h for f, h in protocol['input_bindings'].items())
    old = read(previous/'SUMMARY.json')
    rows = old['cells'] if 'model' in old else old['cells'][model]
    original_comparison = old.get('full_vs_direct') or old['models'][model]['full_vs_direct']
    sources = read(SOURCE/'SOURCES.json')
    inputs = [previous/'PROTOCOL.json', previous/'SUMMARY.json', Path(__file__).resolve(),
              Path(__file__).resolve().parent.parent/'paper_source_flow_v1.py',
              Path(__file__).resolve().parent.parent/'paper_source_flow_v2.py',
              Path(__file__).resolve().parent.parent/'paper_text_capacity_v1.py',
              Path(__file__).resolve().parent.parent/'paper_source_feedback_guard_v1.py',
              Path(__file__).resolve().parent.parent/'paper_source_surfaces_v2.py',
              Path(__file__).resolve().parent.parent/'paper_visual_lines_v1.py']
    for row in rows:
        page = row['page']
        inputs.append(Path(row['direct_groups']['folder'])/'render/GeneratedScreen.png')
        if row['full']['status'] == 'rendered':
            folder = Path(row['full']['folder'])
            inputs.extend(folder/f for f in ('unified-dsl.json', 'render/GeneratedScreen.json'))
            inputs.append(Path(row['full']['folder'])/'render/GeneratedScreen.png')
    bindings = {str(f): sha(f) for f in inputs}
    output.mkdir(exist_ok=False)
    save(output/'PROTOCOL.json', dict(pages=protocol['pages'], model=model, new_api_calls=0,
         input_bindings=bindings, selection='Fixed order. Source anchors and ownership gate only. SSIM is evaluated after acceptance.'))
    emit = HtmlEmitter(node)

    def one(row):
        page = row['page']
        if row['full']['status'] != 'rendered':
            return dict(row, optimized=row['full'])
        original = Path(row['full']['folder'])
        entry = sources[page]['entry']
        image, _ = load_srgb(Path(entry['receipt']['reference']), assume_untagged_srgb=True)
        root = output/f'page-{page}'
        root.mkdir()
        dsl = read(original/'unified-dsl.json')
        shallow = read(protocol['cases'][page]['shallow'])
        shallow['background'] = dsl['background']
        local = dict(locals=[dict(group_id=c['id'], root=c['root']) for c in dsl['components']])
        folder = emit(root/'baseline', shallow, local, entry)
        assert diagnostics(folder) == diagnostics(original), 'BASELINE_LAYOUT_DRIFT'
        record = read(protocol['cases'][page]['paint'])
        html, _, composed = compile_html(shallow, local, entry['preflight'])
        html, _ = lower_landmarks(paint_html(html, record), composed)
        check = root/'baseline-painted'
        check.mkdir()
        render(check, html, entry, node)
        assert sha(check/'render/GeneratedScreen.png') == sha(original/'render/GeneratedScreen.png'), 'BASELINE_PIXELS_DRIFT'
        final, history = feedback(folder, root, entry, image, emit)
        if final == folder:
            result = dict(row['full'], history=history)
        else:
            sh, local = (read(final/f'{name}.json') for name in ('shallow', 'local'))
            record = read(protocol['cases'][page]['paint'])
            sh, local, _ = common_paint(sh, local, entry, record, image)
            html, _, dsl = compile_html(sh, local, entry['preflight'])
            code, _ = lower_landmarks(paint_html(html, record), dsl)
            dest = root/'final'
            dest.mkdir()
            value = render(dest, code, entry, node)
            assert diagnostics(final) == diagnostics(dest)
            save(dest/'unified-dsl.json', dsl)
            save(dest/'STRONG_GATE.json', read(final/'STRONG_GATE.json'))
            result = dict(status='rendered', ssim=value, folder=str(dest), history=history,
                          geometry_issues=sum(gate_inventory(final).values()))
        save(root/'RESULT.json', result)
        print(page, row['full']['ssim'], result['ssim'], row['direct_groups']['ssim'],
              [(step['kind'], step['accepted_groups']) for step in history], flush=True)
        return dict(row, optimized=result)

    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(one, rows))
    assert all(sha(f) == h for f, h in bindings.items())
    summary = dict(model=model, new_api_calls=0, pages=protocol['pages'], cells=rows,
                   optimized_vs_original=paired(rows, 'optimized', 'full'),
                   optimized_vs_direct=paired(rows, 'optimized', 'direct_groups'),
                   original_vs_direct=original_comparison)
    save(output/'SUMMARY.json', summary)
    print({key: value for key, value in summary.items() if key != 'cells'}, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('node')
    parser.add_argument('--model', required=True)
    args = parser.parse_args()
    run(args.previous.resolve(), args.output.resolve(), args.node, args.model)


if __name__ == '__main__':
    main()
