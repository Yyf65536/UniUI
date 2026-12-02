"""Bounded source-only perception revision; never consumes generated pixels/scores.

Top-level grouping is immutable. Corrections have explicit identities and cannot
delete existing leaves. An invalid patch fails closed, rather than cherry-picking
the subset that looks useful. This stage is optional, not silently enabled.
"""
from copy import deepcopy
import hashlib
import json
import re

from .dsl_execution import _number
from .leaf_execution import build_leaf_plan

STYLE_KEYS = {'offset', 'width', 'height', 'fontSize', 'fontWeight', 'lineHeight',
              'color', 'backgroundColor', 'textAlign', 'borderRadius'}
PROP_KEYS = {'text', 'size'}
COLOR = re.compile(r'#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?\Z')


def dsl_digest(dsl):
    return hashlib.sha256(json.dumps(dsl, sort_keys=True, ensure_ascii=False,
        separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _style(style):
    if not isinstance(style, dict) or set(style) - STYLE_KEYS:
        raise ValueError('VISUAL_STYLE_KEYS')
    for key, value in style.items():
        if key == 'offset':
            valid = isinstance(value, list) and len(value) == 2 and all(_number(x) for x in value)
        elif key in ('color', 'backgroundColor'):
            valid = isinstance(value, str) and bool(COLOR.fullmatch(value))
        elif key == 'fontWeight':
            valid = str(value) in ('normal', 'bold', *map(str, range(100, 1000, 100)))
        elif key == 'textAlign':
            valid = value in ('left', 'right', 'center', 'justify', 'start', 'end')
        else:
            valid = _number(value) and (value >= 0 if key == 'borderRadius' else value > 0)
        if not valid:
            raise ValueError('VISUAL_STYLE_VALUE:' + key)


def apply_visual_patch(dsl, patch, canvas):
    build_leaf_plan(dsl, canvas)
    if not isinstance(patch, dict) or set(patch) != {'dsl_sha256', 'group_backgrounds', 'leaf_updates', 'text_additions'}:
        raise ValueError('VISUAL_PATCH_SCHEMA')
    if patch['dsl_sha256'] != dsl_digest(dsl):
        raise ValueError('VISUAL_PATCH_SOURCE_HASH')
    for key, limit in [('group_backgrounds', len(dsl['children'])), ('leaf_updates', 64), ('text_additions', 24)]:
        if not isinstance(patch[key], list) or len(patch[key]) > limit:
            raise ValueError('VISUAL_PATCH_LIMIT:' + key)
    result = deepcopy(dsl)
    groups = {g['id']: g for g in result['children']}
    nodes = {leaf['id']: leaf for g in groups.values() for leaf in g['children']}
    seen = set()
    for item in patch['group_backgrounds']:
        if not isinstance(item, dict) or set(item) != {'id', 'color'}:
            raise ValueError('VISUAL_BACKGROUND_SCHEMA')
        key = item['id']
        if key not in groups or key in seen or not isinstance(item['color'], str) or not COLOR.fullmatch(item['color']):
            raise ValueError('VISUAL_BACKGROUND_VALUE')
        seen.add(key); groups[key]['style']['backgroundColor'] = item['color']
    seen = set()
    for item in patch['leaf_updates']:
        if not isinstance(item, dict) or set(item) != {'id', 'style', 'properties'}:
            raise ValueError('VISUAL_UPDATE_SCHEMA')
        key = item['id']
        if key not in nodes or key in seen:
            raise ValueError('VISUAL_UPDATE_ID')
        seen.add(key); _style(item['style'])
        props = item['properties']
        if not isinstance(props, dict) or set(props) - PROP_KEYS:
            raise ValueError('VISUAL_UPDATE_PROPERTIES')
        if 'text' in props and (not isinstance(props['text'], str) or not props['text'].strip()
                               or len(props['text']) > 300 or not isinstance(nodes[key].get('properties', {}).get('text'), str)):
            raise ValueError('VISUAL_UPDATE_TEXT')
        if 'size' in props and (not _number(props['size']) or props['size'] <= 0):
            raise ValueError('VISUAL_UPDATE_SIZE')
        nodes[key]['style'].update(item['style'])
        nodes[key].setdefault('properties', {}).update(props)
    ids = {result['id'], *groups, *nodes}
    for item in patch['text_additions']:
        if not isinstance(item, dict) or set(item) != {'group_id', 'id', 'text', 'style'}:
            raise ValueError('VISUAL_ADDITION_SCHEMA')
        gid, key, text = item['group_id'], item['id'], item['text']
        if gid not in groups or not isinstance(key, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9:_-]{0,95}', key) or key in ids:
            raise ValueError('VISUAL_ADDITION_ID')
        if not isinstance(text, str) or not text.strip() or len(text) > 300:
            raise ValueError('VISUAL_ADDITION_TEXT')
        _style(item['style'])
        if not {'offset', 'width', 'height', 'fontSize', 'color'} <= set(item['style']):
            raise ValueError('VISUAL_ADDITION_REQUIRED_STYLE')
        groups[gid]['children'].append({'id': key, 'type': 'text',
            'properties': {'text': text}, 'style': deepcopy(item['style']), 'children': []})
        ids.add(key)
    build_leaf_plan(result, canvas)
    return result


def completion_prompt(dsl, audit):
    return '''Audit and minimally complete the supplied UI DSL against ONLY the original reference image.
This is a perception stage, not generated-code feedback. Detector warnings are fallible candidates, not truth.
Check every group's solid background (especially colored headers and bottom navigation), visible missing text,
literal OCR, font size/line breaks and icon box/size hints. Inspect the source even where detectors miss text.
Do not invent obscured content, repaint images, change the page structure, remove nodes, add an image of the whole page,
or encode a screenshot. Preserve correct information. No generated results or scores are available or relevant.
Group positions and dimensions and root are immutable. Existing leaf geometry may be corrected only from the source.
All positions are CANONICAL pixels, local to their group; native image is reading detail only.
Return one JSON object with EXACTLY these fields (empty lists if no changes):
{"dsl_sha256":"HASH", "group_backgrounds":[{"id":"GROUP_ID","color":"#RRGGBB"}],
 "leaf_updates":[{"id":"EXISTING_LEAF_ID","style":{},"properties":{}}],
 "text_additions":[{"group_id":"GROUP_ID","id":"UNIQUE_NEW_ID","text":"visible source text",
 "style":{"offset":[0,0],"width":20,"height":12,"fontSize":10,"color":"#FFFFFF"}}]}
group_backgrounds only for uniform fill (do not replace a gradient with arbitrary solid).
leaf_updates: max64, unique ids. Style allowed: offset,width,height,fontSize,fontWeight,lineHeight,color,backgroundColor,textAlign,borderRadius.
Properties allowed: text (only already-text leaves, nonempty <=300 chars), size (positive icon hint).
text_additions: max24, only genuinely omitted visible labels, not duplicates or guessed words. Nonempty <=300 chars.
No other keys, no deletion, no children replacement. Hex colors only. Do not move a leaf outside its fixed group.
Use newlines only where source has separate lines. Return a small patch, NOT a replacement DSL.
HASH: ''' + dsl_digest(dsl) + '\nSOURCE-ONLY AUDIT:\n' + json.dumps(audit, ensure_ascii=False) + '\nDSL:\n' + json.dumps(dsl, ensure_ascii=False)
