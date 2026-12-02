"""Opt-in source-only color regions/bands for initial and repair prompts.

No candidate DSL, output image or score enters measurement. No geometry is
automatically changed or accepted. Visible crop components are fallible source
evidence, explicitly NOT complete surface bounds or control roles.
"""
from copy import deepcopy
import math
from .group_checkpoints import digest

CONTRACT = 'source_visible_region_inputs_v1'
PARAMETERS = {'palette_max': 8, 'minimum_exact_color_fraction': .02,
    'component_minimum_canonical_width': 12, 'component_minimum_canonical_height': 12,
    'component_minimum_fill_fraction': .8, 'row_minimum_dominant_fraction': .55,
    'row_band_minimum_canonical_height': 4}
LIMITS = ('Exact source colors only. JPEG noise, gradients, shadows, text holes and crop '
    'truncation may cause missing or misleading regions. Components are visible COLOR '
    'areas, NOT control identity, ownership or complete surface extents. Crop-edge '
    'contact does not prove a surface boundary; row-majority color does not prove '
    'that the whole band is uniform. No automatic insertion, deletion, clamp or acceptance.')


def validate_config(config):
    flag = config.get('source_region_evidence_contract')
    if flag not in (None, CONTRACT):
        raise ValueError('UNKNOWN_SOURCE_REGION_EVIDENCE_CONTRACT')
    if flag and (not config.get('accepted_grouping_dir') or any(config.get(k) != v for k, v in {
        'source_pipeline_revision': 'source_execution_v6', 'grouping_mode': 'grounded_v1',
        'local_coordinate_contract': 'declared_source_frame_v1', 'local_structure': 'semantic_leaves_v1',
        'local_skeleton_schema_contract': 'source_shallow_schema_v1',
    }.items())):
        raise ValueError('SOURCE_REGION_REQUIRES_BOUND_SOURCE_ACCEPTED_DECLARED_SHALLOW')
    return flag


def measure(native, canvas, parent):
    """Only native sRGB pixels + canonical SOURCE group xyxy; no DSL argument."""
    import numpy as np
    from scipy.ndimage import label, find_objects
    values = [*canvas, *parent]
    if (len(canvas) != 2 or len(parent) != 4 or any(type(v) not in (int, float)
            or not math.isfinite(v) for v in values) or min(canvas) <= 0
            or parent[2] <= parent[0] or parent[3] <= parent[1]
            or min(parent[:2]) < 0 or parent[2] > canvas[0] or parent[3] > canvas[1]):
        raise ValueError('REGION_EVIDENCE_SOURCE_FRAME')
    sx, sy = native.width/canvas[0], native.height/canvas[1]
    if min(sx, sy) <= 0 or not all(math.isfinite(v) for v in (sx, sy)):
        raise ValueError('REGION_EVIDENCE_SOURCE_SCALE')
    x, y, right, bottom = parent
    nb = [math.floor(x*sx), math.floor(y*sy), math.ceil(right*sx), math.ceil(bottom*sy)]
    crop = np.asarray(native.convert('RGB'))[nb[1]:nb[3], nb[0]:nb[2]]
    colors, counts = np.unique(crop.reshape(-1, 3), axis=0, return_counts=True)
    palette = [i for i in np.argsort(-counts, kind='stable')[:PARAMETERS['palette_max']]
        if counts[i]/(crop.shape[0]*crop.shape[1]) >= PARAMETERS['minimum_exact_color_fraction']]
    regions = []
    for i in palette:
        color = colors[i]; labels, _ = label(np.all(crop == color, axis=2))
        for identity, slices in enumerate(find_objects(labels), 1):
            if slices is None: continue
            ys, xs = slices; w, h = (xs.stop-xs.start)/sx, (ys.stop-ys.start)/sy
            if (w < PARAMETERS['component_minimum_canonical_width']
                    or h < PARAMETERS['component_minimum_canonical_height']): continue
            area = int(np.sum(labels[slices] == identity))
            fraction = area/((xs.stop-xs.start)*(ys.stop-ys.start))
            if fraction < PARAMETERS['component_minimum_fill_fraction']: continue
            edges = [name for name, yes in (('left', xs.start == 0), ('top', ys.start == 0),
                ('right', xs.stop == crop.shape[1]), ('bottom', ys.stop == crop.shape[0])) if yes]
            regions.append({'color_rgb': color.tolist(), 'group_xywh': [
                (nb[0]+xs.start)/sx-x, (nb[1]+ys.start)/sy-y, w, h],
                'exact_pixel_count': area, 'fill_fraction': fraction, 'crop_edge_contacts': edges,
                'complete_surface_extent_proven': False, 'role': 'unclassified_source_color_region'})
    runs = []; current = None
    for row_index, row in enumerate(crop):
        cs, ns = np.unique(row, axis=0, return_counts=True); i = int(np.argmax(ns))
        color = tuple(int(v) for v in cs[i]) if float(ns[i])/crop.shape[1] >= PARAMETERS['row_minimum_dominant_fraction'] else None
        if current and current['color'] == color: current['end'] = row_index+1
        else:
            if current: runs.append(current)
            current = {'color': color, 'start': row_index, 'end': row_index+1}
    if current: runs.append(current)
    bands = [{'color_rgb': list(a['color']), 'group_y_interval': [(nb[1]+a['start'])/sy-y,
        (nb[1]+a['end'])/sy-y], 'minimum_row_fraction': PARAMETERS['row_minimum_dominant_fraction'],
        'entire_band_uniform_or_surface_proven': False} for a in runs if a['color'] is not None
        and (a['end']-a['start'])/sy >= PARAMETERS['row_band_minimum_canonical_height']]
    return {'schema': CONTRACT, 'parameters': deepcopy(PARAMETERS), 'canvas': list(canvas),
        'parent_page_xyxy': list(parent), 'native_crop_xyxy': nb, 'native_to_canonical_scale': [sx, sy],
        'palette': [{'color_rgb': colors[i].tolist(), 'exact_pixel_fraction': float(counts[i])/(crop.shape[0]*crop.shape[1])} for i in palette],
        'regions': regions, 'row_bands': bands, 'limits': LIMITS,
        'measurement_uses_dsl_output_or_scores': False, 'automatic_geometry_changes': False}


def bind_measurement(native, source, group_id, box):
    source.check()
    value = measure(native, source.canvas, box)
    value.update(group_id=group_id, native_sha256=source.manifest['native_sha256'],
        source_bindings=deepcopy(source.bindings))
    value['measurement_sha256'] = digest(value)
    source.check()
    return value


def source_prompt(value):
    import json
    # Binding paths are audit provenance, not UI observations. Keep the exact
    # native/measurement digests and all visible facts in the model projection.
    view=deepcopy(value)
    for item in view.get('groups',[view]):item.pop('source_bindings',None)
    return ('\nSOURCE VISIBLE COLOR REGIONS AND ROW BANDS — SOURCE INPUT, NOT OUTPUT FEEDBACK:\n'
        + json.dumps(view, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        + '\nUse these visible source areas with the clean source pixels/OCR, not as exact control boxes. '
        'One group can contain DIFFERENT background color bands: do not paint the whole group the '
        'header color or place equal-colored text on it when the source has white behind that text. '
        'Keep source content, positions, and readable foreground/background colors. Regions may be '
        'cropped or absent; do not invent missing extents/roles or blindly copy a truncated component '
        'as a complete surface. Geometry is canonical GROUP pixels; PAGE position is the recorded '
        'group origin. Respect response schema and parent bounds. No extra retry or acceptance override.')
