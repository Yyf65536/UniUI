"""Conservative raster measurements inside source OCR boxes, before generation.

OCR box height is not a font-size label. Measure contrasting source pixels only
when the sampled box has a mostly uniform perimeter. Never infer exact fonts,
change source boxes, or alter generated typography. Ambiguous crops are explicit.
"""
import math
from pathlib import Path
import numpy as np
from PIL import Image
from viewport_v4.common import sha
from viewport_v4.live import ocr_evidence

PERIMETER_DISTANCE = 16
INK_DISTANCE = 32
MIN_PERIMETER_AGREEMENT = .8


def measure(image, box):
    x0, y0, x1, y1 = [math.floor(box[0]), math.floor(box[1]), math.ceil(box[2]), math.ceil(box[3])]
    if x0 < 0 or y0 < 0 or x1 > image.width or y1 > image.height or x1-x0 < 3 or y1-y0 < 3:
        return {'status': 'ambiguous', 'reason': 'source crop invalid or too small'}
    pixels = np.asarray(image.crop((x0, y0, x1, y1)).convert('RGB')).astype(np.int16)
    border = np.concatenate((pixels[0], pixels[-1], pixels[1:-1, 0], pixels[1:-1, -1]))
    background = np.median(border, axis=0)
    agreement = float(np.mean(np.max(np.abs(border-background), axis=1) <= PERIMETER_DISTANCE))
    common = {'sample_box_xyxy': [x0, y0, x1, y1], 'perimeter_agreement': agreement,
              'perimeter_median_rgb': background.tolist()}
    if agreement < MIN_PERIMETER_AGREEMENT:
        return dict(common, status='ambiguous', reason='heterogeneous perimeter; no single background established')
    mask = np.max(np.abs(pixels-background), axis=2) >= INK_DISTANCE
    # Remove isolated raster noise only, without selecting a text/component by score.
    visited = np.zeros(mask.shape, dtype=bool)
    components = []
    for y, x in zip(*np.where(mask)):
        if visited[y, x]:
            continue
        stack = [(int(y), int(x))]; visited[y, x] = True; points = []
        while stack:
            cy, cx = stack.pop(); points.append((cy, cx))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = cy+dy, cx+dx
                    if 0 <= ny < mask.shape[0] and 0 <= nx < mask.shape[1] and mask[ny, nx] and not visited[ny, nx]:
                        visited[ny, nx] = True; stack.append((ny, nx))
        if len(points) >= 2:
            components.append(points)
    if not components:
        return dict(common, status='ambiguous', reason='no stable contrasting pixels')
    points = np.asarray([p for c in components for p in c])
    ymin, xmin = points.min(axis=0); ymax, xmax = points.max(axis=0)
    coverage = len(points)/mask.size
    clipped = bool(xmin == 0 or ymin == 0 or xmax == mask.shape[1]-1 or ymax == mask.shape[0]-1)
    tight = [int(xmin)+x0, int(ymin)+y0, int(xmax)+x0+1, int(ymax)+y0+1]
    return dict(common, status='measured' if not clipped and coverage <= .55 else 'ambiguous',
                reason='source-only contrasting pixel union; may include icons' if not clipped and coverage <= .55 else 'edge contact or dense foreground; possibly clipped/decorative',
                contrast_pixel_box_xyxy=tight, contrast_pixel_width=tight[2]-tight[0],
                contrast_pixel_height=tight[3]-tight[1], foreground_fraction=coverage,
                component_count=len(components), touches_sample_edge=clipped,
                exact_font_size=None, not_an_output_font_constraint=True)


def observe(entry):
    reference = Path(entry['receipt']['reference'])
    assert sha(reference) == entry['receipt']['reference_sha256']
    result = {}
    with Image.open(reference) as source:
        for gid, rows in ocr_evidence(entry).items():
            result[gid] = [{'source_ocr_id': row['source_ocr_id'], 'text': row['text'],
                            'ocr_box_xyxy': row['canonical_box'],
                            'raster': measure(source, row['canonical_box'])} for row in rows]
    return result
