"""One optional typed canvas underlay supported by a closed source perimeter."""
import json

import numpy as np

from paper_source_rectangles_v1 import observe


def surface(image, groups):
    rgb = np.asarray(image.convert('RGB'))
    h, w = rgb.shape[:2]
    candidates = []
    for record in observe(image):
        x1, y1, x2, y2 = record['box']
        area = (x2-x1)*(y2-y1)
        if (not 0.22*w*h <= area <= 0.9*w*h or record['flat_color_fraction'] < 0.22
                or not (0 < x1 < x2 < w and 0 < y1 < y2 < h)):
            continue
        color = tuple(bytes.fromhex(record['color'][1:]))
        inner = (rgb[y1, x1:x2], rgb[y2-1, x1:x2], rgb[y1:y2, x1], rgb[y1:y2, x2-1])
        if any(np.mean(np.all(edge == color, axis=1)) < 0.94 for edge in inner):
            continue
        outer = (rgb[y1-1, x1:x2], rgb[y2, x1:x2], rgb[y1:y2, x1-1], rgb[y1:y2, x2])
        border = tuple(map(int, outer[0][len(outer[0])//2]))
        if border == color or any(np.mean(np.all(edge == border, axis=1)) < 0.94 for edge in outer):
            continue
        owners = []
        for group in groups:
            a,b,c,d = group['core_box']
            overlap = max(0, min(x2, c)-max(x1, a)) * max(0, min(y2, d)-max(y1, b))
            if overlap >= 0.85*(c-a)*(d-b):
                owners.append(group['id'])
        if len(owners) >= 3:
            candidates.append(dict(schema='uniui-canvas-underlay-v1', box=[x1-1,y1-1,x2+1,y2+1],
                                   fill=record['color'], border='#%02x%02x%02x'%border,
                                   border_width=1, source_groups=owners))
    return candidates[0] if len(candidates) == 1 else None


def layer_style(record):
    x1,y1,x2,y2 = record['box']
    return dict(position='absolute', left=x1, top=y1, width=x2-x1, height=y2-y1,
                borderWidth=record['border_width'], backgroundColor=record['fill'],
                borderColor=record['border'])


def html_underlay(page, record, css):
    marker = '<main style="'
    if page.count(marker) != 1:
        raise ValueError('EXPECTED_ONE_COMPILER_CANVAS')
    begin = page.index(marker) + len(marker)
    close = page.index('">', begin)
    style = css(dict(layer_style(record), zIndex=-1, pointerEvents='none'))
    layer = f'<div aria-hidden="true" style="{style}"></div>'
    return page[:close] + ';isolation:isolate">' + layer + page[close+2:]


def rn_underlay(code, record):
    marker = 'backgroundColor:'
    start = code.index('testID="uniform-viewport"')
    end = code.index('}}>', code.index(marker, start)) + 3
    layer = '<View pointerEvents="none" style={' + json.dumps(layer_style(record)) + '}/>'
    return code[:end] + layer + code[end:]


def surround_color(image):
    rgb = np.asarray(image.convert('RGB'))
    color = tuple(map(int, rgb[0, 0]))
    edges = (rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1])
    if all(np.mean(np.all(edge == color, axis=1)) >= .95 for edge in edges):
        return '#%02x%02x%02x' % color
    return None


def reveal(local, groups, image, record, surround):
    """Remove a uniform group fill that masks two independently observed canvas surfaces."""
    from copy import deepcopy

    pixels = np.asarray(image.convert('RGB'))
    outside = tuple(bytes.fromhex(surround[1:]))
    inside = tuple(bytes.fromhex(record['fill'][1:]))
    x1,y1,x2,y2 = record['box']
    out = deepcopy(local)
    owners = {g['id']: g['box'] for g in groups}
    changes = []
    for item in out['locals']:
        style = item['root']['style']
        color = style.get('backgroundColor')
        if color not in (record['fill'], surround):
            continue
        a,b,c,d = map(round,owners[item['group_id']])
        patch = pixels[b:d,a:c]
        y,x = np.ogrid[b:d,a:c]
        interior = (x>x1)&(x<x2-1)&(y>y1)&(y<y2-1)
        exterior = (x<x1)|(x>=x2)|(y<y1)|(y>=y2)
        support_in = int(np.count_nonzero(interior & np.all(patch==inside, axis=2)))
        support_out = int(np.count_nonzero(exterior & np.all(patch==outside, axis=2)))
        minimum = max(256, round((c-a)*(d-b)*.02))
        if min(support_in,support_out) >= minimum:
            del style['backgroundColor']
            changes.append(dict(group=item['group_id'], prior_color=color, interior_support=support_in,
                                exterior_support=support_out))
    return out,changes
