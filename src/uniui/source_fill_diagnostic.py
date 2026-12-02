"""Source-only fill coverage measurements, not a quality score or repair gate.

A declared opaque fill need not occupy its whole source bounding box: rounded
corners, text, occlusion, gradients and an incorrect box can all change coverage.
These measurements help review a DSL declaration; they never delete a fill,
infer a new glyph box, rewrite a DSL, rank pages or examine generated pixels.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import math
import re

import numpy as np
from PIL import Image

CONTRACT = 'source_opaque_fill_coverage_diagnostic_v1'
COLOR_TOLERANCE = 24  # Maximum per-channel sRGB distance; diagnostic, not a gate.


def native_box(box, canvas_size, native_size):
    """Map xywh endpoints independently, preserving the exact page aspect scale."""
    if (not isinstance(box, (list, tuple)) or len(box) != 4 or
            not all(isinstance(v, (int, float)) and not isinstance(v, bool)
                    and math.isfinite(v) for v in box) or min(box[2:]) <= 0):
        raise ValueError('SOURCE_FILL_FINITE_BOX')
    for size in (canvas_size, native_size):
        if (not isinstance(size, (list, tuple)) or len(size) != 2 or
                not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in size)):
            raise ValueError('SOURCE_FILL_INTEGER_CANVAS')
    x, y, w, h = box
    if x < 0 or y < 0 or x+w > canvas_size[0] or y+h > canvas_size[1]:
        raise ValueError('SOURCE_FILL_OUTSIDE_CANVAS_NO_CLAMP')
    # Divide after multiplying endpoints. Precomputing 1920/667 can make the
    # exact full-page endpoint evaluate as 1920.0000000000002 and ceil to 1921.
    result = [math.floor(x*native_size[0]/canvas_size[0]),
              math.floor(y*native_size[1]/canvas_size[1]),
              math.ceil((x+w)*native_size[0]/canvas_size[0]),
              math.ceil((y+h)*native_size[1]/canvas_size[1])]
    # Protect against tiny floating-point endpoint overshoot; do not clamp it.
    if result[2] > native_size[0] or result[3] > native_size[1]:
        raise ValueError('SOURCE_FILL_NATIVE_ENDPOINT_OUTSIDE')
    return result


def _color(value):
    if not isinstance(value, str) or re.fullmatch(r'#[0-9a-fA-F]{6}', value) is None:
        return None
    return [int(value[i:i+2], 16) for i in (1, 3, 5)]


def _uncertain_paint(nodes):
    for node in nodes:
        style, props = node.get('style', {}), node.get('properties', {})
        if any('gradient' in k.lower() for field in (style, props) for k in field):
            return 'gradient_declared_in_leaf_or_ancestor'
        opacity = style.get('opacity', props.get('opacity', 1))
        if isinstance(opacity, bool) or not isinstance(opacity, (int, float)) or opacity != 1:
            return 'nonopaque_or_unknown_leaf_or_ancestor'
    return None


def measure_fills(plan, native_srgb, *, ancestor_nodes=None):
    """Measure every leaf, recording all exclusions rather than a favorable subset.

    Caller must bind/rebuild the plan from the original DSL and verify source
    hashes. No image normalization, pixel edits or input mutation occurs here.
    Rounded/bordered boxes remain bounding-box measurements, not a paint mask.
    """
    if not isinstance(native_srgb, Image.Image) or native_srgb.mode != 'RGB':
        raise ValueError('SOURCE_FILL_REQUIRES_ALREADY_NORMALIZED_RGB')
    if not isinstance(plan, dict) or plan.get('schema') != 'leaf-execution-v1':
        raise ValueError('SOURCE_FILL_REQUIRES_LEAF_PLAN')
    size = plan.get('canvas')
    native_box([0, 0, *(size or [])], size, native_srgb.size)
    if not isinstance(plan.get('leaves'), list):
        raise ValueError('SOURCE_FILL_LEAVES')
    ancestors = ancestor_nodes or {}
    rows, seen = [], set()
    for leaf in plan['leaves']:
        key = leaf.get('key')
        if not isinstance(key, str) or not key or key in seen:
            raise ValueError('SOURCE_FILL_UNIQUE_LEAF_KEY')
        seen.add(key)
        row = {k: deepcopy(leaf.get(k)) for k in
               ('key', 'source_id', 'group_id', 'type', 'render_mode', 'global_box')}
        row['declaration'] = deepcopy(leaf.get('decoration', {}))
        fill = row['declaration'].get('backgroundColor')
        color = _color(fill)
        reason = ('no_explicit_background_fill' if fill is None else
                  'unsupported_color_not_opaque_six_digit_hex' if color is None else None)
        reason = reason or _uncertain_paint(
            [*ancestors.get(leaf.get('group_id'), []), leaf.get('node', {})])
        if reason:
            row.update(status='abstained', reason=reason)
            rows.append(row)
            continue
        try:
            box = native_box(leaf.get('global_box'), size, native_srgb.size)
        except ValueError as exc:
            row.update(status='abstained', reason=str(exc))
            rows.append(row)
            continue
        crop = native_srgb.crop(box)
        pixels = np.asarray(crop, dtype=np.int16)
        distance = np.max(np.abs(pixels-np.array(color, dtype=np.int16)), axis=2)
        close = distance <= COLOR_TOLERANCE
        ys, xs = np.nonzero(close)
        support = ([int(xs.min())+box[0], int(ys.min())+box[1],
                    int(xs.max())+1+box[0], int(ys.max())+1+box[1]] if len(xs) else None)
        # Near white is another literal source statistic, not a background label.
        near_white = np.min(pixels, axis=2) >= 240
        row.update(status='measured', native_crop_xyxy=box, declared_srgb=color,
                   native_crop_rgb_pixel_sha256=hashlib.sha256(crop.tobytes()).hexdigest(),
                   crop_pixels=int(distance.size), matching_pixels=int(close.sum()),
                   matching_fraction=float(close.mean()),
                   exact_fraction=float((distance == 0).mean()),
                   near_white_fraction=float(near_white.mean()),
                   color_distance_quantiles={str(q): float(np.quantile(distance, q))
                                             for q in (0, .25, .5, .75, 1)},
                   matching_pixel_envelope_native_xyxy=support,
                   envelope_is_not_a_glyph_box=True,
                   declaration_is_not_changed=True)
        rows.append(row)
    return {'schema': CONTRACT, 'canvas': list(size), 'native_size': list(native_srgb.size),
            'color_tolerance_max_channel_srgb': COLOR_TOLERANCE,
            'rows': rows, 'measured': sum(r['status'] == 'measured' for r in rows),
            'abstained': sum(r['status'] == 'abstained' for r in rows),
            'policy': 'All original leaves; source-only opaque-fill bounding-box statistics. '
                      'No automatic truth labels, threshold gate, ranking, inferred correction, '
                      'generated-pixel input, quality score or old endpoint recovery.'}
