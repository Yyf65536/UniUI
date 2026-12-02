"""Re-render frozen DeepSeek DSL with source-bound feedback, without provider calls."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from paper_pipeline_v1.clients import verify_release
from paper_source_flow_v1 import center_y, fragments, separators, typography, vertical, width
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
    return read(folder/'render/GeneratedScreen.json')['diagnostics']


def validation(kind, before, after, proofs):
    boxes = {row['id']: row['box'] for row in after['dslGeometry']}
    first, last = fragments(before), fragments(after)
    if kind == 'separators':
        return all(max(abs(a-b) for a, b in zip(boxes[p['node']], p['target'], strict=True)) <= 1
                   for p in proofs)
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
    for kind, rule in (('separators', separators), ('vertical', vertical), ('typography', typography)):
        local = read(folder/'local.json')
        before = diagnostics(folder)
        args = (observe(image),) if kind == 'separators' else ()
        revised, proofs = rule(local, entry, before, *args)
        if not proofs:
            continue
        after = emit(destination/kind, shallow, revised, entry)
        grouped = defaultdict(list)
        for proof in proofs:
            grouped[proof['group']].append(proof)
        new_issues = gate_inventory(after) - gate_inventory(folder)
        approved = {gid for gid, rows in grouped.items()
                    if not any(issue[1] == gid for issue in new_issues)
                    and validation(kind, before, diagnostics(after), rows)}
        if approved and approved != grouped.keys():
            selected = dict(local, locals=[b if a['group_id'] in approved else a
                            for a, b in zip(local['locals'], revised['locals'], strict=True)])
            after = emit(destination/(kind+'-accepted'), shallow, selected, entry)
        if approved and (gate_inventory(after)-gate_inventory(folder)
                         or any(not validation(kind, before, diagnostics(after), grouped[gid]) for gid in approved)):
            approved.clear()
        history.append(dict(kind=kind, proposals=proofs, accepted_groups=sorted(approved),
                            candidate=str(after), added_issues=list(new_issues.elements())))
        if approved:
            folder = after
    return folder, history


def run(previous, output, node):
    protocol = read(previous/'PROTOCOL.json')
    verify_release(protocol['release_manifest'], protocol['release_sha256'])
    assert all(sha(f) == h for f, h in protocol['input_bindings'].items())
    old = read(previous/'SUMMARY.json')
    model = old['model']
    sources = read(SOURCE/'SOURCES.json')
    inputs = [previous/'PROTOCOL.json', previous/'SUMMARY.json', Path(__file__).resolve(),
              Path(__file__).resolve().parent.parent/'paper_source_flow_v1.py']
    for row in old['cells']:
        page = row['page']
        inputs.append(Path(row['direct_groups']['folder'])/'render/GeneratedScreen.png')
        if row['full']['status'] == 'rendered':
            folder = previous/model/'full'/f'page-{page}'/'shared-feedback/final'
            inputs.extend(folder/f for f in ('local.json', 'shallow.json', 'STRONG_GATE.json',
                                              'render/GeneratedScreen.json'))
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
        folder = previous/model/'full'/f'page-{page}'/'shared-feedback/final'
        entry = sources[page]['entry']
        image, _ = load_srgb(Path(entry['receipt']['reference']), assume_untagged_srgb=True)
        root = output/f'page-{page}'
        root.mkdir()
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
        rows = list(pool.map(one, old['cells']))
    assert all(sha(f) == h for f, h in bindings.items())
    summary = dict(model=model, new_api_calls=0, pages=protocol['pages'], cells=rows,
                   optimized_vs_original=paired(rows, 'optimized', 'full'),
                   optimized_vs_direct=paired(rows, 'optimized', 'direct_groups'),
                   original_vs_direct=old['full_vs_direct'])
    save(output/'SUMMARY.json', summary)
    print({key: value for key, value in summary.items() if key != 'cells'}, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('node')
    args = parser.parse_args()
    run(args.previous.resolve(), args.output.resolve(), args.node)


if __name__ == '__main__':
    main()
