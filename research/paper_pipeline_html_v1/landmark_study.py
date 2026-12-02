"""Measure semantic wrapper lowering on the same saved layouts."""
import argparse
from pathlib import Path
import subprocess

from PIL import Image, ImageChops

from evaluate_html import DEFAULT_IGNORED_STRUCT_TAGS, evaluate_pair
from viewport_v4.common import ROOT, read, save

from .landmarks import lower_landmarks


def run(pilot, feedback, output, node):
    sources = read(pilot/'SOURCES.json')
    protocol = read(pilot/'PROTOCOL.json')
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    for model in protocol['models']:
        for page in protocol['pages']:
            initial = Path(read(feedback/model/f'page-{page}'/'RESULT.json')['final']['folder'])
            case = output/model/f'page-{page}'
            case.mkdir(parents=True)
            dsl = read(initial/'unified-dsl.json')
            original = initial/'index.html'
            html, tags = lower_landmarks(original.read_text(encoding='utf-8'), dsl)
            generated = case/'index.html'
            generated.write_text(html, encoding='utf-8')
            subprocess.run([node, str(ROOT/'renderers/html-layout-render.js'), str(generated),
                            str(case/'render'), *map(str, dsl['canvas'])], check=True, timeout=90)
            before = read(initial/'render/GeneratedScreen.json')['diagnostics']
            after = read(case/'render/GeneratedScreen.json')['diagnostics']
            with Image.open(initial/'render/GeneratedScreen.png') as a, Image.open(case/'render/GeneratedScreen.png') as b:
                pixel_equal = a.size == b.size and ImageChops.difference(a.convert('RGB'), b.convert('RGB')).getbbox() is None
            if before != after or not pixel_equal:
                raise ValueError(f'LANDMARK_LAYOUT_DRIFT:{model}:{page}')
            reference = Path(sources[page]['reference_html'])
            rows.append(dict(model=model, page=page, tags=tags, pixel_equal=pixel_equal,
                             before=evaluate_pair(reference, original, DEFAULT_IGNORED_STRUCT_TAGS),
                             after=evaluate_pair(reference, generated, DEFAULT_IGNORED_STRUCT_TAGS)))
            print(model, page, dict(tags), flush=True)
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
