"""Replay the shared Mobile v1 feedback and its ablations with HTML measurements."""
import argparse
from collections import Counter
from pathlib import Path
import subprocess

from PIL import Image, ImageChops

from paper_pipeline_v1.pipeline import postprocess
from uniui.fullpage_metrics import fullframe_ssim, load_srgb
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.gates import gate
from viewport_v4.live import ocr_evidence
from viewport_v8.source_layout import bind_tree, union

from .compiler import compile_html


class HtmlEmitter:
    def __init__(self, node):
        self.node = node

    def __call__(self, folder, shallow, local, entry):
        html, proof, dsl = compile_html(shallow, local, entry['preflight'])
        folder.mkdir(parents=True, exist_ok=False)
        for name, value in [('shallow', shallow), ('local', local), ('unified-dsl', dsl),
                            ('compile-proof', proof)]:
            save(folder / f'{name}.json', value)
        source = folder / 'index.html'
        source.write_text(html, encoding='utf-8')
        subprocess.run([self.node, str(ROOT/'renderers/html-layout-render.js'), str(source),
                        str(folder/'render'), *map(str, dsl['canvas'])], check=True, timeout=90)
        capture = read(folder/'render/GeneratedScreen.json')
        ids = [row['id'] for row in capture['diagnostics']['dslGeometry']]
        expected = [row['id'] for row in proof['nodes']] + [c['id'] for c in dsl['components']]
        if Counter(ids) != Counter(expected):
            raise ValueError('HTML_DSL_GEOMETRY_COVERAGE_MISMATCH')
        save(folder/'STRONG_GATE.json', gate(dsl, capture))
        return folder


def compare(folder, entry):
    """Evaluate exact source-matched text anchors and report gate issues separately."""
    capture = read(folder/'render/GeneratedScreen.json')['diagnostics']
    fragments = {}
    for fragment in capture['dslTextFragments']:
        fragments.setdefault(fragment['id'], []).extend(fragment['lineBoxes'])
    evidence = ocr_evidence(entry)
    anchors = {}
    for group in read(folder/'local.json')['locals']:
        root = group['root']
        binding, _ = bind_tree(root, evidence[group['group_id']])
        def visit(node):
            ident = node['id']
            if node['kind'] == 'text' and ident in binding and fragments.get(ident):
                source = binding[ident]['source_box']
                render = union(fragments[ident])
                anchors[ident] = dict(group=group['group_id'], source=source, rendered=render,
                                      center_error_xy=[abs(source[i]+source[i+2]-render[i]-render[i+2])/2
                                                       for i in (0, 1)])
            for child in node.get('children', []):
                visit(child)
        visit(root)
    original, _ = load_srgb(Path(entry['receipt']['reference']), assume_untagged_srgb=True)
    screenshot, _ = load_srgb(folder/'render/GeneratedScreen.png', assume_untagged_srgb=True)
    issues = read(folder/'STRONG_GATE.json')['issues']
    return dict(folder=str(folder), gate_issues=dict(Counter(row['code'] for row in issues)),
                source_text_anchors=anchors, metrics=fullframe_ssim(original, screenshot))


def replay(pilot, output, node):
    protocol = read(pilot/'PROTOCOL.json')
    sources = read(pilot/'SOURCES.json')
    emitter = HtmlEmitter(node)
    output.mkdir(parents=True, exist_ok=False)
    for model in protocol['models']:
        for page in protocol['pages']:
            entry = sources[page]['entry']
            old = pilot/model/f'page-{page}'
            case = output/model/f'page-{page}'
            shallow, local = [read(old/f'{name}.json') for name in ('shallow', 'local')]
            baseline = emitter(case/'raw', shallow, local, entry)
            with Image.open(old/'html/render/index.png') as a, Image.open(baseline/'render/GeneratedScreen.png') as b:
                pixel_equal = a.size == b.size and ImageChops.difference(a.convert('RGB'), b.convert('RGB')).getbbox() is None
            if not pixel_equal:
                raise ValueError(f'RAW_RENDER_DRIFT:{model}:{page}')
            arms = postprocess(baseline, case/'mobile-feedback', entry, emit=emitter)
            comparisons = {name: compare(folder, entry) for name, folder in arms.items()}
            save(case/'RESULT.json', dict(input_dsl_sha256=sha(old/'local.json'),
                                          input_source_sha256=entry['receipt']['reference_sha256'],
                                          raw_matches_pilot_pixels=True, arms=comparisons))
            print(model, page, 'shared feedback replayed', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pilot', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('node')
    args = parser.parse_args()
    replay(args.pilot.resolve(), args.output.resolve(), args.node)


if __name__ == '__main__':
    main()
