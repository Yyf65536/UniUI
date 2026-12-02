"""Measure rectangular flat-color surfaces from source pixels only."""
from collections import Counter

import numpy as np
from scipy.ndimage import binary_fill_holes, find_objects, label


def observe(image):
    pixels = np.asarray(image.convert('RGB'), dtype=np.int32)
    packed = pixels[:, :, 0] * 65536 + pixels[:, :, 1] * 256 + pixels[:, :, 2]
    height, width = packed.shape
    minimum = max(400, round(width * height * 0.00035))
    result = []
    for value, total in Counter(packed.ravel()).most_common(14):
        if total < minimum:
            break
        components, _ = label(packed == value)
        counts = np.bincount(components.ravel())
        for index, region in enumerate(find_objects(components), 1):
            if region is None:
                continue
            y, x = region
            w, h = x.stop - x.start, y.stop - y.start
            area = w * h
            if w < 24 or h < 14 or not minimum <= area < width * height * 0.96:
                continue
            coverage = counts[index] / area
            # A thin closed perimeter can surround child content, but a thin
            # open line or a sparse glyph cluster is not a surface.
            if coverage < 0.82 and (coverage < 0.025 or
                                      np.mean(binary_fill_holes(components[region] == index)) < 0.94):
                continue
            result.append(dict(box=[x.start, y.start, x.stop, y.stop], color=f'#{value:06x}',
                               flat_color_fraction=round(float(coverage), 3)))
    return sorted(result, key=lambda row: (row['box'][1], row['box'][0], row['color']))


def for_group(rectangles, group):
    l, t, r, b = group['box']
    rows = []
    for row in rectangles:
        x1, y1, x2, y2 = row['box']
        intersection = max(0, min(x2, r)-max(x1, l)) * max(0, min(y2, b)-max(y1, t))
        if not intersection:
            continue
        fraction = intersection / ((x2-x1)*(y2-y1))
        if fraction >= 0.7 or intersection >= 0.5*(r-l)*(b-t):
            rows.append(dict(row, intersection_fraction=round(fraction, 3),
                             local_box=[round(x1-l, 2), round(y1-t, 2), round(x2-l, 2), round(y2-t, 2)]))
    if len(rows) > 36:
        rows = sorted(rows, key=lambda row: -(row['box'][2]-row['box'][0])*(row['box'][3]-row['box'][1]))[:36]
    return sorted(rows, key=lambda row: (row['box'][1], row['box'][0]))
