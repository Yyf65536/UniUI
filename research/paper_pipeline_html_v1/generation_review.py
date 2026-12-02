"""Collect immutable generation experiments for the fixed fourteen metrics."""
import argparse
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha


RUNS = [
    ('evidence_v2', 'html-generation-v2-matched10-20261109'),
    ('plan_v3', 'html-generation-plan-v3-luna3-20261109'),
    ('validation_v4', 'html-generation-v4-luna10-20261109'),
    ('validation_v4', 'html-generation-v4-glm10-20261109'),
    ('validation_v4', 'html-generation-v4-deepseek10-20261109'),
]


def collect(output, label):
    cache = {}
    for file in output.glob('batch*/RESULTS.json'):
        for row in read(file)['rows']:
            if row.get('metrics'):
                cache[(row['page'], row['image_sha256'])] = (row, str(file))
    rows, reused, pending = [], [], []
    for variant, name in RUNS:
        root = ROOT/'outputs'/name
        if not root.exists(): continue
        protocol = read(root/'PROTOCOL.json')
        for model in protocol['models']:
            for page in protocol['pages']:
                for arm in ('direct_groups', 'raw', 'full'):
                    file = root/model/arm/f'page-{page}'/'RESULT.json'
                    if not file.exists():
                        pending.append(dict(variant=variant, model=model, page=page, arm=arm)); continue
                    result = read(file)
                    row = dict(variant=variant, model=model, page=page, arm=arm,
                               render_folder=result.get('folder') if result['status']=='rendered' else None,
                               render_status=result['status'], previous_ssim=result.get('ssim'), result_file=str(file))
                    if row['render_folder']:
                        image_hash = sha(Path(row['render_folder'])/'render/GeneratedScreen.png')
                        witness = cache.get((page, image_hash))
                        if witness:
                            old, path = witness
                            reused.append(dict(row=dict(deepcopy(old), **row), witness=path, witness_sha256=sha(path),
                                               same_source_page=True, same_image_sha256=image_hash))
                            continue
                    rows.append(row)
    save(output/(label+'_INPUT.json'), dict(rows=rows, sources=str(ROOT/'outputs/html-paper-v1-matched-metrics-20261109/SOURCES.json')))
    save(output/(label+'_REUSED.json'), reused)
    save(output/(label+'_PENDING.json'), pending)
    print(dict(fresh_rows=len(rows), reused=len(reused), pending=len(pending)))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path); p.add_argument('label')
    a = p.parse_args(); collect(a.output.resolve(), a.label)
