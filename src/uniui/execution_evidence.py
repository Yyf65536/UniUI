"""Measured render diagnostics, NOT an evaluator or automatic layout correction."""
from collections import defaultdict
import json
import re
import unicodedata


def normalize(text):
    return ''.join(unicodedata.normalize('NFKC', str(text)).split())


def reference_texts(uied):
    rows = []
    for c in uied.get('compos', []):
        if c.get('class') != 'Text' or not c.get('text_content'):
            continue
        p = c.get('position', {})
        if not all(k in p for k in ('column_min', 'row_min', 'column_max', 'row_max')):
            continue
        rows.append({'text': c['text_content'], 'box': [p[k] for k in ('column_min', 'row_min', 'column_max', 'row_max')]})
    return rows


def ownership_prompt(uied):
    return ('\nReference detector text anchors (approximate xyxy on this canvas; may be fragmented or incomplete; '
            'the screenshot is authoritative):\n' + json.dumps(reference_texts(uied), ensure_ascii=False))


def evidence(uied, diagnostics):
    reference, rendered = reference_texts(uied), diagnostics.get('textGeometry', [])
    refs, actual = defaultdict(list), defaultdict(list)
    for row in reference:
        refs[normalize(row['text'])].append(row)
    for row in rendered:
        actual[normalize(row['text'])].append(row)
    anchors = []
    for text in sorted(refs.keys() & actual.keys()):
        if len(text) < 2 or len(refs[text]) != 1 or len(actual[text]) != 1:
            continue
        ref, cur = refs[text][0], actual[text][0]
        delta = [round(cur['box'][i] - ref['box'][i], 2) for i in (0, 1)]
        anchors.append({'text': ref['text'], 'reference_box': ref['box'], 'candidate_box': cur['box'],
                        'delta_candidate_minus_reference_xy': delta,
                        'position_warning': abs(delta[0]) > 8 or abs(delta[1]) > 8})
    overlaps = []
    for i, a in enumerate(rendered):
        for b in rendered[i+1:]:
            largest = 0
            for x in a.get('lineBoxes', [a['box']]):
                for y in b.get('lineBoxes', [b['box']]):
                    area = max(0, min(x[2], y[2])-max(x[0], y[0])) * max(0, min(x[3], y[3])-max(x[1], y[1]))
                    denom = min((x[2]-x[0])*(x[3]-x[1]), (y[2]-y[0])*(y[3]-y[1]))
                    largest = max(largest, area / denom if denom > 0 else 0)
            if largest > .35:
                overlaps.append({'first': a, 'second': b, 'intersection_over_smaller_line': round(largest, 3)})
    duplicates = [{'text': key, 'candidate_count': len(rows), 'reference_detected_count': len(refs.get(key, []))}
                  for key, rows in actual.items() if len(key) >= 2 and len(rows) > max(1, len(refs.get(key, [])))]
    numeric_wraps=[]
    for cur in rendered:
        text=normalize(cur['text'])
        if not re.fullmatch(r'[+−-]?[0-9][0-9.,]*%?',text):continue
        lines=[]
        for box in cur.get('lineBoxes',[]):
            if box[2]<=box[0] or box[3]<=box[1]:continue
            if not any(abs(box[1]-old[1])<=1 for old in lines):lines.append(box)
        if len(lines)<2:continue
        matching=refs.get(text,[])
        numeric_wraps.append({'text':cur['text'],'line_count':len(lines),'candidate_box':cur['box'],
            'line_boxes':lines,'element_box':cur.get('elementBox'),'css':cur.get('css',{}),
            'unwrapped_ink_width_lower_bound':round(sum(b[2]-b[0] for b in lines),2),
            'reference_box':matching[0]['box'] if len(matching)==1 else None})
    return {'version': 'measured-text-v2', 'generation_requests': 0, 'matching': 'unique NFKC whitespace-normalized literals only',
            'position_tolerance_px': 8, 'overlap_threshold': .35, 'anchors': anchors,
            'overlap_risks': overlaps, 'duplicate_risks': duplicates,'numeric_wrap_risks':numeric_wraps,
            'reference_detected_text_count': len(reference), 'candidate_text_count': len(rendered),
            'capture_truncated': diagnostics.get('textGeometryTruncated', False),
            'warning': 'Detector and DOM glyph boxes differ. Warnings require screenshot confirmation. Numeric wrapping is a candidate defect, not proof the reference is single-line. Ink-width sums are lower bounds, not exact font measurements. Match reference font weight/size and available column space; do not hide overflow, truncate values, or globally shrink text. Unmatched text is not proof of omission; duplicates may be legitimate. No metric values used.'}


def feedback_prompt(data):
    return json.dumps({**{k: v for k, v in data.items() if k not in ('anchors','overlap_risks','duplicate_risks','numeric_wrap_risks')},
                       'anchors': [r for r in data['anchors'] if r['position_warning']][:12],
                       'overlap_risks': data['overlap_risks'][:12],
                       'duplicate_risks': data['duplicate_risks'][:12],
                       'numeric_wrap_risks':data.get('numeric_wrap_risks',[])[:12]}, ensure_ascii=False)
