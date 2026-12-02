"""Source-OCR-supported typography estimate; no candidate image or scores.

This is an opt-in estimate, not OCR ground truth or an automatic font-family
recognizer. Ambiguous/merged/far-away boxes are rejected, never forced to fit.
"""
from collections import defaultdict
from copy import deepcopy
import math
import re

from .source_anchors import _box, _contains_center, _font_ink_metrics, _iou, _text, _valid_atom


def calibrate_source_typography(dsl, atoms):
    out = deepcopy(dsl)
    groups = out.get('children', [])
    boxes = {g['id']:_box(g) for g in groups}
    candidates, specs = [], []
    report = {'schema':'source-typography-v1', 'changes':[], 'skipped':[],
              'policy':'Unique nearby full-literal OCR ink width; unchanged literal/weight/family; no render or score input.'}
    for g in groups:
        owned = [a for a in atoms if _valid_atom(a) and a.get('text') and
                 [k for k,b in boxes.items() if _contains_center(b,a['canvas_box'])] == [g['id']]]
        texts = defaultdict(list)
        for a in owned:
            texts[re.sub(r'\s+',' ',a['text']).strip()].append(a)
        for n in g['children']:
            t = _text(n); s = n['style']; p = n.get('properties', {})
            if not t or '\n' in p.get('text','') or len(t) < 2:
                continue
            if len(texts[t]) != 1 or sum(_text(x)==t for x in g['children']) != 1:
                continue
            a = texts[t][0]
            size = s.get('fontSize',p.get('fontSize',12))
            if not isinstance(size,(int,float)) or isinstance(size,bool) or not math.isfinite(size) or size <= 0:
                continue
            if (_iou(_box(n, boxes[g['id']][:2]),a['canvas_box']) < .5 or
                    p.get('textFlow') == 'wrap' or
                    (p.get('textFlow') != 'single_line' and s['height'] >= size*1.8)):
                continue
            candidates.append((n,a,size))
            specs.append({'id':n['id'],'text':p['text'],'size':size,
                          'weight':str(s.get('fontWeight',p.get('fontWeight','normal'))),
                          'line_height':s.get('lineHeight',size*1.2)})
    metrics = _font_ink_metrics(specs)
    if specs and len(metrics) != len(specs):
        raise ValueError('FONT_RUNTIME_UNAVAILABLE_OR_INCOMPLETE')
    report['measured_candidates'] = len(specs)
    for n,a,size in candidates:
        m = metrics[n['id']]; s = n['style']; b = a['canvas_box']
        width = m['left']+m['right']; height = m['ascent']+m['descent']
        if width <= 0 or height <= 0:
            continue
        ratio = (b[2]-b[0])/width
        estimate = round(size*ratio, 3)
        projected_height = height*ratio
        if not (.65 <= ratio <= 1.35 and 6 <= estimate <= 36 and
                .55 <= projected_height/(b[3]-b[1]) <= 1.25):
            report['skipped'].append({'id':n['id'],'reason':'inconsistent_or_merged_ink_evidence','ratio':ratio})
            continue
        if abs(estimate-size) < .3:
            continue
        before = deepcopy(s)
        s['fontSize'] = estimate
        if 'lineHeight' in s:
            s['lineHeight'] = round(s['lineHeight']*ratio, 3)
        report['changes'].append({'id':n['id'],'source_atom':a['id'],'source_box':b,
            'runtime_ink':m,'font_size_before':size,'font_size_estimate':estimate,
            'before':before,'after':deepcopy(s)})
    return out, report
