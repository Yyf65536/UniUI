"""Source-only geometry reconciliation; never receives renderings or scores."""
from copy import deepcopy
from collections import defaultdict
import json
import math
from pathlib import Path
import re
import subprocess


# This is a font probe, not a page renderer or an image-based feedback step.
# It measures the unchanged RN Web font stack on synthetic text at the exact
# DSL size/weight/line height. No reference/candidate pixels or scores enter it.
_FONT_PROBE = r'''
const { chromium } = require('playwright');
let input = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', chunk => input += chunk);
process.stdin.on('end', async () => {
  let browser;
  try {
    browser = await chromium.launch({headless: true});
    const page = await browser.newPage();
    const metrics = await page.evaluate(specs => {
      const ctx = document.createElement('canvas').getContext('2d');
      const family = '-apple-system, system-ui, "Segoe UI", Roboto, Helvetica, Arial, sans-serif';
      return Object.fromEntries(specs.map(s => {
        const el = document.createElement('div');
        Object.assign(el.style, {position:'absolute', left:'0', top:'0',
          padding:'0', margin:'0', border:'0', whiteSpace:'pre', width:'max-content',
          fontFamily:family, fontSize:s.size+'px', fontWeight:s.weight,
          lineHeight:s.line_height+'px'});
        el.append(document.createTextNode(s.text));
        const marker = document.createElement('span');
        Object.assign(marker.style, {display:'inline-block', width:'0', height:'0',
          padding:'0', margin:'0', border:'0', verticalAlign:'baseline'});
        el.append(marker);
        document.body.append(el);
        ctx.font = s.weight+' '+s.size+'px '+family;
        const m = ctx.measureText(s.text);
        const result = {advance:m.width, left:m.actualBoundingBoxLeft,
          right:m.actualBoundingBoxRight, ascent:m.actualBoundingBoxAscent,
          descent:m.actualBoundingBoxDescent,
          baseline:marker.getBoundingClientRect().top-el.getBoundingClientRect().top};
        el.remove();
        return [s.id, result];
      }));
    }, JSON.parse(input));
    process.stdout.write(JSON.stringify(metrics));
  } catch (error) {
    process.stderr.write(String(error));
    process.exitCode = 1;
  } finally {
    if (browser) await browser.close();
  }
});
'''


def _font_ink_metrics(specs):
    if not specs:
        return {}
    try:
        process = subprocess.run(['node', '-e', _FONT_PROBE],
            input=json.dumps(specs, ensure_ascii=False), text=True,
            capture_output=True, timeout=20, check=True,
            cwd=Path(__file__).resolve().parents[2])
        return json.loads(process.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        # A missing browser/font runtime is an explicit no-op, not guessed ink.
        return {}


def _ink_offset(node, metrics, source, origin):
    style, props = node['style'], node.get('properties', {})
    size = style.get('fontSize', props.get('fontSize', 12))
    keys = ('advance', 'left', 'right', 'ascent', 'descent', 'baseline')
    if any(not isinstance(metrics.get(k), (int, float)) or not math.isfinite(metrics[k]) for k in keys):
        return None
    ink_width, ink_height = metrics['left']+metrics['right'], metrics['ascent']+metrics['descent']
    sw, sh = source[2]-source[0], source[3]-source[1]
    # A broad merged detector or implausible font mismatch is not an ink anchor.
    if not (ink_width > 0 and ink_height > 0 and .5 <= sw/ink_width <= 1.5 and .5 <= sh/ink_height <= 1.5):
        return None
    align = style.get('textAlign', props.get('textAlign', 'left'))
    if align in ('left', 'start'):
        x = source[0] + metrics['left']
    elif align in ('right', 'end'):
        x = source[2] - metrics['right'] + metrics['advance'] - style['width']
    elif align == 'center':
        x = (source[0]+source[2]+metrics['left']-metrics['right']+metrics['advance']-style['width'])/2
    else:
        return None
    y = (source[1]+source[3]+metrics['ascent']-metrics['descent'])/2-metrics['baseline']
    offset = [x-origin[0], y-origin[1]]
    if max(abs(a-b) for a,b in zip(offset, style['offset'])) > size/2:
        return None
    return [round(v, 6) for v in offset]


def _text(node):
    value = node.get('properties', {}).get('text', '')
    return re.sub(r'\s+', ' ', value).strip() if isinstance(value, str) else ''


def _box(node, origin=(0, 0)):
    s = node.get('style', {})
    x, y = s['offset']
    return [origin[0] + x, origin[1] + y,
            origin[0] + x + s['width'], origin[1] + y + s['height']]


def _intersects(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def _contains_center(box, point_box):
    x, y = (point_box[0] + point_box[2]) / 2, (point_box[1] + point_box[3]) / 2
    return box[0] <= x < box[2] and box[1] <= y < box[3]


def _valid_atom(atom):
    box = atom.get('canvas_box')
    return (isinstance(box, list) and len(box) == 4 and
            all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in box)
            and box[2] > box[0] and box[3] > box[1])


def _iou(a, b):
    inter = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    total = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter
    return inter / total if total > 0 else 0


def reconcile_source_anchors(dsl: dict, atoms: list[dict], canvas) -> tuple[dict, dict]:
    """Reconcile source-supported columns, components and text ink positions.

    An OCR text box is not used as a widget box: the text rule accounts for
    unchanged font ink and alignment. Other rules use a uniquely supported
    component envelope. Ambiguity is a no-op; no visual feedback is accepted.
    """
    out = deepcopy(dsl)
    report = {"schema": "source-anchors-v1", "changes": [], "skipped": []}
    groups = out.get('children', [])
    valid = [a for a in atoms if _valid_atom(a)]
    boxes = {g['id']: _box(g) for g in groups}
    specs = []
    source_texts = {re.sub(r'\s+', ' ', a['text']).strip() for a in valid if a.get('text')}
    for group in groups:
        for node in group['children']:
            style, props = node['style'], node.get('properties', {})
            size = style.get('fontSize', props.get('fontSize', 12))
            text = props.get('text', '')
            uses_row_anchor = (props.get('semantic_item') and
                               style.get('textAlign', props.get('textAlign')) == 'right')
            if (not isinstance(text, str) or not text or '\n' in text or
                    (_text(node) not in source_texts and not uses_row_anchor) or
                    not isinstance(size, (int, float)) or size <= 0 or props.get('textFlow') == 'wrap' or
                    (props.get('textFlow') != 'single_line' and style['height'] >= size*1.8)):
                continue
            specs.append({'id':node['id'], 'text':text, 'size':size,
                          'weight':str(style.get('fontWeight', props.get('fontWeight', 'normal'))),
                          'line_height':style.get('lineHeight', size*1.2)})
    ink_metrics = _font_ink_metrics(specs)
    report['font_probe'] = {'requested':len(specs), 'measured':len(ink_metrics),
                            'input':'DSL literal and unchanged runtime font only; no image input'}
    for group in groups:
        gid, gb = group['id'], boxes[group['id']]
        origin = gb[:2]
        owned = [a for a in valid if [k for k, box in boxes.items()
                                     if _contains_center(box, a['canvas_box'])] == [gid]]
        texts = defaultdict(list)
        for a in owned:
            if a.get('text'):
                texts[re.sub(r'\s+', ' ', a['text']).strip()].append(a)
        leaves = group['children']
        anchored = {n['id']: texts[_text(n)][0] for n in leaves
                    if _text(n) and len(texts[_text(n)]) == 1 and
                    sum(_text(m) == _text(n) for m in leaves) == 1}
        columns = defaultdict(list)
        for leaf in leaves:
            props, style = leaf.get('properties', {}), leaf['style']
            if (not _text(leaf) or leaf['id'] in anchored or
                    style.get('textAlign', props.get('textAlign')) != 'right' or
                    not props.get('semantic_item')):
                continue
            right = _box(leaf, origin)[2]
            columns[round(right * 2) / 2].append(leaf)
        for members in columns.values():
            rows = {n['properties']['semantic_item'] for n in members}
            if len(rows) < 2 or len(members) < 4:
                continue
            row_anchors = [n for n in leaves if n['id'] in anchored and
                           n.get('properties', {}).get('semantic_item') in rows]
            if {n['properties']['semantic_item'] for n in row_anchors} != rows:
                continue
            if not any(_intersects(_box(n, origin), anchored[a['id']]['canvas_box'])
                       for n in members for a in row_anchors):
                continue
            top = min(_box(n, origin)[1] for n in members)
            bottom = max(_box(n, origin)[3] for n in members)
            candidates = []
            for atom in owned:
                b = atom['canvas_box']
                if atom.get('text') or (b[3] - b[1]) < 1.5 * (b[2] - b[0]):
                    continue
                if b[1] > top + 2 or b[3] < bottom - 2 or b[2] > gb[2]:
                    continue
                if any(_intersects(b, a['canvas_box']) for a in anchored.values()):
                    continue
                if any(_contains_center(_box(n, origin), b) for n in leaves if not _text(n)):
                    continue
                positions = [[b[2] - origin[0] - n['style']['width'], n['style']['offset'][1]]
                             for n in members]
                if any(p[0] < 0 or p[0] + n['style']['width'] > group['style']['width']
                       for p, n in zip(positions, members)):
                    continue
                if any(_intersects([origin[0]+p[0], origin[1]+p[1], b[2],
                                    origin[1]+p[1]+n['style']['height']], a['canvas_box'])
                       for p, n in zip(positions, members) for a in anchored.values()):
                    continue
                candidates.append((atom, positions))
            if len(candidates) != 1:
                report['skipped'].append({'group_id': gid, 'reason': 'column_envelope_ambiguous',
                                          'candidate_count': len(candidates)})
                continue
            atom, positions = candidates[0]
            for leaf, offset in zip(members, positions):
                before = deepcopy(leaf['style'])
                # The orphan column has no OCR literals of its own. Transfer
                # vertical row alignment only from a unique, nearby exact-text
                # anchor in the same semantic row; keep its own box and font.
                row = leaf['properties']['semantic_item']
                lb = _box(leaf, origin)
                nearby = [n for n in row_anchors
                          if n['properties']['semantic_item'] == row and
                          abs((_box(n, origin)[1]+_box(n, origin)[3]-lb[1]-lb[3])/2)
                          <= min(n['style']['height'], leaf['style']['height'])/2]
                if len(nearby) == 1:
                    source_box = anchored[nearby[0]['id']]['canvas_box']
                    y = (source_box[1]+source_box[3]-leaf['style']['height'])/2-origin[1]
                    member_ink = ink_metrics.get(leaf['id'])
                    anchor_ink = ink_metrics.get(nearby[0]['id'])
                    # Use the member's own unchanged glyph metrics, not the
                    # source anchor's font or a copied line-box height. Only
                    # transfer this center when the row anchor itself is a
                    # plausible, close OCR ink match.
                    if (member_ink and anchor_ink and
                            _ink_offset(nearby[0], anchor_ink, source_box, origin) is not None):
                        ink_y = ((source_box[1]+source_box[3]+member_ink['ascent']-member_ink['descent'])/2
                                 -member_ink['baseline']-origin[1])
                        size = leaf['style'].get('fontSize', leaf.get('properties', {}).get('fontSize', 12))
                        if abs(ink_y-y) <= size/2:
                            y = ink_y
                    if 0 <= y <= group['style']['height']-leaf['style']['height']:
                        offset[1] = y
                leaf['style']['offset'] = [round(v, 6) for v in offset]
                report['changes'].append({'id': leaf['id'], 'rule': 'orphan_repeated_column',
                    'source_atom': atom['id'], 'before': before, 'after': deepcopy(leaf['style'])})
        # A source component can contain both a card and its text. Move its
        # semantic subtree together only for a near-identical, unique box;
        # never reinterpret a broad merged detector as a small standalone icon.
        components = [n for n in leaves if not _text(n)]
        moved = set()
        for node in components:
            original_box = _box(node, origin)
            matches = [a for a in owned if not a.get('text') and _iou(original_box, a['canvas_box']) >= .9]
            if len(matches) != 1:
                continue
            atom = matches[0]
            if sum(_iou(_box(n, origin), atom['canvas_box']) >= .9 for n in components) != 1:
                continue
            b = atom['canvas_box']
            dx = (b[0]+b[2]-original_box[0]-original_box[2])/2
            dy = (b[1]+b[3]-original_box[1]-original_box[3])/2
            if max(abs(dx), abs(dy)) < .05:
                continue
            item = node.get('properties', {}).get('semantic_item')
            members = [node]
            if item:
                members += [n for n in leaves if n is not node and n.get('properties', {}).get('semantic_item') == item
                            and _contains_center(original_box, _box(n, origin))]
            if any(n['id'] in moved for n in members):
                continue
            positions = [[n['style']['offset'][0]+dx, n['style']['offset'][1]+dy] for n in members]
            # Match the already-frozen leaf validator's 2px rounding tolerance.
            # A fractional source-supported crossing must not be clamped or
            # rejected just because groups were rounded independently. Never
            # move visible content outside the actual screenshot canvas.
            canvas_width, canvas_height = canvas.size if hasattr(canvas, 'size') else canvas
            if any(x < -2 or y < -2 or x+n['style']['width'] > group['style']['width']+2 or
                   y+n['style']['height'] > group['style']['height']+2 or
                   origin[0]+x < 0 or origin[1]+y < 0 or
                   origin[0]+x+n['style']['width'] > canvas_width or
                   origin[1]+y+n['style']['height'] > canvas_height
                   for (x,y), n in zip(positions, members)):
                continue
            for leaf, offset in zip(members, positions):
                before = deepcopy(leaf['style'])
                leaf['style']['offset'] = [round(v, 6) for v in offset]
                moved.add(leaf['id'])
                report['changes'].append({'id':leaf['id'],'rule':'unique_component_center',
                    'source_atom':atom['id'],'before':before,'after':deepcopy(leaf['style'])})
        for node in leaves:
            if node['id'] not in anchored or node['id'] not in ink_metrics:
                continue
            source = anchored[node['id']]['canvas_box']
            if _iou(_box(node, origin), source) < .5:
                continue
            offset = _ink_offset(node, ink_metrics[node['id']], source, origin)
            if offset is None or max(abs(a-b) for a,b in zip(offset,node['style']['offset'])) < .05:
                continue
            x,y = offset
            w,h = node['style']['width'], node['style']['height']
            cw,ch = canvas.size if hasattr(canvas, 'size') else canvas
            if (x < -2 or y < -2 or x+w > group['style']['width']+2 or y+h > group['style']['height']+2 or
                    origin[0]+x < 0 or origin[1]+y < 0 or origin[0]+x+w > cw or origin[1]+y+h > ch):
                continue
            before = deepcopy(node['style'])
            node['style']['offset'] = offset
            report['changes'].append({'id':node['id'], 'rule':'exact_source_runtime_ink',
                'source_atom':anchored[node['id']]['id'], 'font_metrics':ink_metrics[node['id']],
                'before':before, 'after':deepcopy(node['style'])})
    return out, report
