"""Restore source-supported solid surfaces on already aligned HTML DSL nodes."""
import argparse
from copy import deepcopy
from pathlib import Path

import numpy as np

from uniui.fullpage_metrics import load_srgb
from viewport_v4.common import read, save
from .feedback import HtmlEmitter, compare
from .web_feedback import gate_inventory

EDGE = 3
COLOR_TOLERANCE = 8


def dominant_color(image, box):
    samples = np.asarray(image.crop(box)).reshape(-1, 3)
    colors, counts = np.unique(samples, axis=0, return_counts=True)
    return tuple(map(int, colors[counts.argmax()]))


def close_fraction(image, box, color):
    samples = np.asarray(image.crop(box), dtype=np.int16)
    return float(np.mean(np.max(np.abs(samples-color), axis=-1) <= COLOR_TOLERANCE))


def evidence(reference, rendered, box):
    left, top, right, bottom = map(round, box)
    w, h = reference.size
    if not (0 <= left < right <= w and 0 <= top < bottom <= h and
            right-left >= 24 and bottom-top >= 18 and (right-left)*(bottom-top) <= w*h/4):
        return None
    interior = (left+EDGE, top+EDGE, right-EDGE, bottom-EDGE)
    color = dominant_color(reference, interior)
    source_fraction = close_fraction(reference, interior, color)
    rendered_fraction = close_fraction(rendered, interior, color)
    if source_fraction < 0.92 or rendered_fraction > 0.12:
        return None
    rendered_color = dominant_color(rendered, interior)
    if max(abs(a-b) for a, b in zip(color, rendered_color)) < 32:
        return None
    sides = [(left-2*EDGE, top+EDGE, left-EDGE, bottom-EDGE),
             (right+EDGE, top+EDGE, right+2*EDGE, bottom-EDGE),
             (left+EDGE, top-2*EDGE, right-EDGE, top-EDGE),
             (left+EDGE, bottom+EDGE, right-EDGE, bottom+2*EDGE)]
    outside = [close_fraction(reference, side, color) for side in sides
               if 0 <= side[0] and 0 <= side[1] and side[2] <= w and side[3] <= h]
    if len(outside) < 3 or any(f > 0.12 for f in outside):
        return None
    return dict(color='#%02x%02x%02x' % color, source_fraction=source_fraction,
                rendered_fraction=rendered_fraction, outside_fractions=outside, measured_box=box)


def propose(local, reference, rendered, diagnostics):
    boxes = {row['id']: row['box'] for row in diagnostics['dslGeometry']}
    out = deepcopy(local)
    changes = []

    def visit(node, group):
        style = node['style']
        if node['kind'] in ('row', 'column', 'icon') and 'backgroundColor' not in style:
            observed = evidence(reference, rendered, boxes[node['id']])
            if observed:
                style['backgroundColor'] = observed['color']
                changes.append(dict(group=group, node=node['id'], **observed))
                return
        for child in node.get('children', []):
            visit(child, group)

    for item in out['locals']:
        visit(item['root'], item['group_id'])
    return out, changes


def run(pilot, feedback, output, node):
    sources = read(pilot/'SOURCES.json')
    protocol = read(pilot/'PROTOCOL.json')
    emit = HtmlEmitter(node)
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for model in protocol['models']:
        for page in protocol['pages']:
            entry = sources[page]['entry']
            arm = read(feedback/model/f'page-{page}'/'RESULT.json')['final']
            baseline = Path(arm['folder'])
            render = baseline/'render'
            diagnostics = read(render/'GeneratedScreen.json')['diagnostics']
            reference, _ = load_srgb(Path(entry['receipt']['reference']), assume_untagged_srgb=True)
            rendered, _ = load_srgb(render/'GeneratedScreen.png', assume_untagged_srgb=True)
            proposed, changes = propose(read(baseline/'local.json'), reference, rendered, diagnostics)
            final = arm
            if changes:
                candidate = emit(output/model/f'page-{page}'/'candidate',
                                 read(baseline/'shallow.json'), proposed, entry)
                next_diag = read(candidate/'render/GeneratedScreen.json')['diagnostics']
                if next_diag != diagnostics or gate_inventory(candidate) != gate_inventory(baseline):
                    raise ValueError(f'SURFACE_PAINT_CHANGED_GEOMETRY:{model}:{page}')
                screenshot, _ = load_srgb(candidate/'render/GeneratedScreen.png', assume_untagged_srgb=True)
                for change in changes:
                    left, top, right, bottom = map(round, change['measured_box'])
                    interior = (left+EDGE, top+EDGE, right-EDGE, bottom-EDGE)
                    color = tuple(bytes.fromhex(change['color'][1:]))
                    change['fraction_after'] = close_fraction(screenshot, interior, color)
                if any(change['fraction_after'] < 0.85 for change in changes):
                    raise ValueError(f'SURFACE_PAINT_DID_NOT_RENDER:{model}:{page}')
                final = compare(candidate, entry)
            rows.append(dict(model=model, page=page, before=arm, after=final, changes=changes))
            print(model, page, len(changes), flush=True)
    save(output/'RESULTS.json', rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('pilot', 'feedback', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('node')
    args = parser.parse_args()
    run(args.pilot.resolve(), args.feedback.resolve(), args.output.resolve(), args.node)


if __name__ == '__main__':
    main()
