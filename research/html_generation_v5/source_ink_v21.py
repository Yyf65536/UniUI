"""Conservative source glyph-ink measurements before generation; no classifier.

OCR text/ownership are unchanged. Reuse the V14 measurement guard at the source
stage, without its generated-preview diagnostics or any post-render patch.
"""
from pathlib import Path
from PIL import Image
import numpy as np
from viewport_v4.common import ROOT, read, save, sha
from .ink_diagnostics_v14 import ink_box


def prepare(previous, destination):
    destination.mkdir(exist_ok=False)
    evidence = destination/'generation-evidence'; evidence.mkdir()
    original = previous/'generation-evidence'
    cases = read(original/'SOURCES.json')
    records = []
    bindings = dict(read(original/'BINDINGS.json'))
    for page, case in cases.items():
        source = Path(case['entry']['receipt']['reference'])
        assert sha(source) == case['entry']['receipt']['reference_sha256']
        pixels = np.asarray(Image.open(source).convert('RGB'))
        advance = read(case['source_advances'])
        for gid, lines in advance['groups'].items():
            # A line can occur in more than one contextual group. Preserve the
            # existing assignment instead of inferring new semantic ownership.
            accepted = []
            for row in lines:
                measured = ink_box(pixels, row['source_box_xyxy'])
                record = dict(page=page, group=gid, ocr_id=row['source_ocr_id'],
                              measured=measured is not None)
                if measured:
                    accepted.append(dict(ocr_id=row['source_ocr_id'],
                        ink_xyxy=measured['box'], ink_width=measured['width'],
                        ink_height=measured['height'], background=measured['background']))
                    record.update(ocr_box=row['source_box_xyxy'], ink=measured)
                records.append(record)
            case['ledger'][gid]['source_glyph_ink'] = dict(
                coordinates='viewport pixels', rows=accepted,
                limits='Conservative high-contrast glyph bounds on homogeneous background; ambiguous/multicolor/border-touching crops skipped. Not font identification, CSS boxes, baselines, line heights or semantic paragraph boundaries.')
        bindings[str(source)] = sha(source)
        bindings[case['source_advances']] = sha(case['source_advances'])
    save(evidence/'SOURCES.json', cases)
    save(destination/'COHORT.json', read(previous/'COHORT.json'))
    save(destination/'MEASUREMENTS.json', dict(source_only=True,
        generated_output_read=False, font_classifier=False, new_api_calls=0, rows=records))
    for file in (Path(__file__).resolve(), Path(__file__).with_name('ink_diagnostics_v14.py'),
                 evidence/'SOURCES.json', destination/'COHORT.json', destination/'MEASUREMENTS.json'):
        bindings[str(file)] = sha(file)
    save(evidence/'BINDINGS.json', bindings)
    save(destination/'READY.json', dict(previous=str(previous), new_api_calls=0,
        unchanged_pages=list(cases), accepted_ink_rows=sum(r['measured'] for r in records),
        total_source_rows=len(records), method='Only additive source glyph-ink geometry; shared by both arms before generation. No font labels or pixel-derived rewrite.'))
    print(dict(status='prepared', accepted=sum(r['measured'] for r in records), total=len(records)))


if __name__ == '__main__':
    import sys
    prepare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
