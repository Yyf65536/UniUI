"""Offline source-distinct text overlap review; no outputs are repaired."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from viewport_v4.common import ROOT, read, save, sha
from .overlap_diagnostics_v12 import additions


def review(run, output, node, arms):
    protocol = read(run / 'PROTOCOL.json')
    cases = read(protocol['sources'])
    capture = Path(__file__).with_name('capture_overlap_v12.cjs')
    detector = Path(__file__).with_name('overlap_diagnostics_v12.py')
    output.mkdir(parents=True, exist_ok=True)
    pending = []
    jobs = []
    for model in protocol['models']:
        for page in protocol['pages']:
            for arm in arms:
                result = run / model / arm / f'page-{page}' / 'RESULT.json'
                if result.exists():
                    jobs.append((model, page, arm, result))
                else:
                    pending.append([model, page, arm])
    def one(job):
        model, page, arm, file = job
        result = read(file)
        folder = output / model / page / arm
        folder.mkdir(parents=True, exist_ok=True)
        record = folder / 'REVIEW.json'
        bindings = {str(f):sha(f) for f in (file, capture, detector)}
        if result['status'] != 'rendered':
            row = dict(model=model, page=page, arm=arm, render_status=result['status'], bindings=bindings, overlaps=None)
        else:
            html = Path(result['folder']) / 'index.html'
            image = Path(result['folder']) / 'render/GeneratedScreen.png'
            bindings.update({str(f):sha(f) for f in (html,image)})
            if record.exists():
                old = read(record)
                assert old['bindings'] == bindings
                return old
            measured = folder / 'DOM.json'
            assert not measured.exists()
            subprocess.run([node,str(capture),str(html),str(measured),*map(str,cases[page]['entry']['receipt']['canvas'])],check=True,timeout=90,capture_output=True,text=True)
            found = {g:r for g,r in additions(cases[page],read(measured)).items() if r}
            row = dict(model=model, page=page, arm=arm, render_status=result['status'], bindings=bindings,
                overlaps=found, pairs=sum(len(r) for r in found.values()), measurement=str(measured), measurement_sha256=sha(measured))
        save(record,row)
        print(model,page,arm,'overlap_pairs',row.get('pairs'),flush=True)
        return row
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(one,jobs))
    save(output/'SUMMARY.json',dict(run=str(run),rows=rows,pending=pending,
        limits='High-confidence intersections of DOM text ranges with distinct source OCR occurrences, requiring at least half the smaller line height. Range boxes are not glyph masks; manual review is still needed. No inference of missing-content absence, no complete visual correctness claim, no output repair or metric selection.'))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('node')
    parser.add_argument('--arms',nargs='+',default=['full','direct_groups'])
    args = parser.parse_args()
    review(args.run.resolve(),args.output.resolve(),args.node,args.arms)
