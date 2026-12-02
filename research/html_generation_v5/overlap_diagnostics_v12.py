"""Find overlapping output text whose source occurrences are distinct."""
from collections import defaultdict
from pathlib import Path
import subprocess
from viewport_v4.common import read, save, sha
from viewport_v4.live import ocr_evidence
from viewport_v8.source_layout import norm
from .color_diagnostics_v11 import diagnostics as previous


def additions(case, measured):
    evidence = ocr_evidence(case['entry'])
    groups = defaultdict(list)
    for row in measured['rows']:
        key = norm(row['text'])
        if len(key) < 4:
            continue
        matches = []
        for index, source in enumerate(evidence.get(row['group'], [])):
            source_key = norm(source['text'])
            start = source_key.find(key)
            if start >= 0 and source_key.count(key) == 1:
                matches.append((index, start, start + len(key), source))
        if len(matches) == 1:
            groups[row['group']].append((row, matches[0]))
    out = defaultdict(list)
    for gid, rows in groups.items():
        for i, (a, sa) in enumerate(rows):
            for b, sb in rows[i+1:]:
                if sa[0] == sb[0]:
                    if min(sa[2], sb[2]) > max(sa[1], sb[1]):
                        continue
                else:
                    x, y = sa[3]['canonical_box'], sb[3]['canonical_box']
                    if not (x[2] <= y[0] or y[2] <= x[0] or x[3] <= y[1] or y[3] <= x[1]):
                        continue
                intersections = []
                for x in a['lines']:
                    for y in b['lines']:
                        w, h = min(x[2], y[2])-max(x[0], y[0]), min(x[3], y[3])-max(x[1], y[1])
                        area = min((x[2]-x[0])*(x[3]-x[1]), (y[2]-y[0])*(y[3]-y[1]))
                        if w >= 3 and h >= max(3, .5*min(x[3]-x[1], y[3]-y[1])) and w*h >= .15*area:
                            intersections.append([max(x[0], y[0]), max(x[1], y[1]), min(x[2], y[2]), min(x[3], y[3])])
                if intersections:
                    out[gid].append(dict(kind='source_distinct_text_overlaps_in_preview',
                        texts=[a['text'], b['text']], preview_overlap_xyxy=intersections,
                        preview_texts=[a, b],
                        source_lines=[dict(text=s[3]['text'], box=s[3]['canonical_box'], normalized_substring_interval=[s[1],s[2]]) for s in (sa,sb)],
                        guidance='These text occurrences are distinct in the source but overlap in the rendered preview. Source line boxes can contain several labels; they are not individual label widths. Resolve common ancestor widths, gaps, natural row heights and font metrics together. A wrapped label needs enough line height in its parent; preserve source-supported single lines where applicable. Preserve text, controls and hierarchy; do not clip, hide or delete content.'))
        out[gid] = out[gid][:8]
    return dict(out)


def diagnostics(case, screenshot, cache, node):
    result = previous(case, screenshot, cache, node)
    output = cache / 'DOM_OVERLAP.json'
    capture = Path(__file__).with_name('capture_overlap_v12.cjs')
    if not output.exists():
        subprocess.run([node,str(capture),str(screenshot.parent.parent/'index.html'),str(output),*map(str,case['entry']['receipt']['canvas'])],check=True,timeout=90)
    records = additions(case, read(output))
    for gid, rows in records.items():
        result['groups'][gid] = rows + result['groups'][gid]
    result['dom_overlap_additions'] = records
    result['dom_overlap_bindings'] = {str(f):sha(f) for f in (Path(__file__).resolve(),capture,output)}
    return result
