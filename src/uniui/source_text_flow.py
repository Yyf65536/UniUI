"""Freeze line intent from source evidence before font/position calibration.

No rendered output, quality score, literal replacement or font shrinking enters
this pass. An OCR box is fallible: ambiguous or distant evidence is a no-op.
"""
from collections import defaultdict
from copy import deepcopy
import math
import re

from .source_anchors import _box, _contains_center, _iou, _text, _valid_atom


def annotate_source_text_flow(dsl, atoms, *, numeric_tokens=False):
    result = deepcopy(dsl)
    groups = result.get('children', [])
    boxes = {g['id']: _box(g) for g in groups}
    audit = {'schema': 'source-text-flow-v2', 'changes': [], 'numeric_tokens': numeric_tokens,
             'policy': 'Unique nearby source OCR, or opt-in atomic numeric-token semantics. No fitting/clipping; numeric rule is not a claim of OCR correctness.'}
    for group in groups:
        source = defaultdict(list)
        for atom in atoms:
            if not _valid_atom(atom) or not isinstance(atom.get('text'), str):
                continue
            if [gid for gid, box in boxes.items() if _contains_center(box, atom['canvas_box'])] != [group['id']]:
                continue
            source[' '.join(atom['text'].split())].append(atom)
        for node in group['children']:
            props, style = node.get('properties', {}), node.get('style', {})
            literal = props.get('text')
            text = _text(node)
            if (not isinstance(literal, str) or not text or '\n' in literal
                    or props.get('textFlow') is not None):
                continue
            # A short individual number is an atomic token, not a paragraph.
            # Preserve its full literal and font even when its box is too narrow;
            # overflow remains visible/audited rather than hidden or shrunk.
            if (numeric_tokens and len(literal) <= 16 and
                    re.fullmatch(r'[+−-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?%?', literal)):
                node.setdefault('properties', {})['textFlow'] = 'single_line'
                audit['changes'].append({'id': node['id'], 'reason': 'atomic_numeric_token',
                                         'textFlow': 'single_line', 'source_atom': None})
                continue
            if (len(source[text]) != 1 or sum(_text(n) == text for n in group['children']) != 1):
                continue
            size = style.get('fontSize', props.get('fontSize', 12))
            if not isinstance(size, (int, float)) or isinstance(size, bool) or not math.isfinite(size) or size <= 0:
                continue
            atom = source[text][0]
            box = atom['canvas_box']
            # A multiline merged OCR box or remote literal must not force nowrap.
            if not (.4 * size <= box[3] - box[1] <= 1.5 * size
                    and _iou(_box(node, boxes[group['id']][:2]), box) >= .3):
                continue
            node.setdefault('properties', {})['textFlow'] = 'single_line'
            audit['changes'].append({'id': node['id'], 'source_atom': atom['id'],
                                     'source_box': box, 'textFlow': 'single_line'})
    return result, audit
