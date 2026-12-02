"""Versioned, opt-in raster-backed local feedback; never an automatic repair.

The old leaf_paint_layers diagnostic is intentionally unchanged. This adapter
includes deterministic chart surfaces and actual DOM text rectangles. A source
pixel contrast witness is not a transcription, source identity or a mask oracle.
"""
import json
import math
import re

import numpy as np

CONTRACT = 'raster_backed_surface_feedback_v1'


def rect_xywh(box):
    x, y, w, h = box
    return [x, y, x+w, y+h]


def valid_box(box):
    return (isinstance(box, (list, tuple)) and len(box) == 4
            and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                    and math.isfinite(v) for v in box)
            and box[2] > box[0] and box[3] > box[1])


def rgb(value):
    if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        return None
    return [int(value[i:i+2], 16) for i in (1, 3, 5)]


def pixels(image, box):
    if not valid_box(box):
        raise ValueError('INVALID_VISIBILITY_BOX')
    l, t, r, b = [math.floor(box[0]), math.floor(box[1]), math.ceil(box[2]), math.ceil(box[3])]
    if l < 0 or t < 0 or r > image.width or b > image.height:
        return {'status': 'outside_canvas', 'box_ltrb': [l, t, r, b]}
    a = np.asarray(image.convert('RGB'))[t:b, l:r].reshape(-1, 3).astype(int)
    spread = (a.max(axis=0)-a.min(axis=0)).tolist()
    return {'status': 'measured', 'box_ltrb': [l, t, r, b], 'pixels': len(a),
            'range_rgb': spread, 'uniform_exact': max(spread) == 0,
            'uniform_color': a[0].tolist() if max(spread) == 0 else None}


def surface_covers(leaf, target):
    """Conservative containment in the painted rounded rectangle, not its AABB.

    Unknown alpha/gradients/model art are out of scope, not proven transparent.
    The leaf compiler implements view/chart wrappers without clipping children.
    """
    d = leaf['decoration']
    if (leaf['render_mode'] not in ('view', 'chart') or rgb(d.get('backgroundColor')) is None
            or d.get('opacity', 1) != 1):
        return False
    radius = d.get('borderRadius', 0)
    if not isinstance(radius, (int, float)) or isinstance(radius, bool) or not math.isfinite(radius) or radius < 0:
        return False
    l, t, r, b = rect_xywh(leaf['global_box'])
    if not valid_box([l, t, r, b]) or not valid_box(target):
        return False
    radius = min(radius, (r-l)/2, (b-t)/2)
    for x, y in ((target[0], target[1]), (target[2], target[1]),
                 (target[0], target[3]), (target[2], target[3])):
        if not (l <= x <= r and t <= y <= b):
            return False
        cx = min(max(x, l+radius), r-radius)
        cy = min(max(y, t+radius), b-radius)
        if (x-cx)**2+(y-cy)**2 > radius**2+1e-9:
            return False
    return True


def covering_siblings(plan, target, target_box):
    leaves = plan['leaves']
    index = next(i for i, leaf in enumerate(leaves) if leaf['key'] == target['key'])
    return [leaf for i, leaf in enumerate(leaves)
            if leaf['group_id'] == target['group_id']
            and (leaf.get('paint_z', 0), i) > (target.get('paint_z', 0), index)
            and surface_covers(leaf, target_box)]


def static_risks(plan):
    rows = []
    for leaf in plan['leaves']:
        if leaf['render_mode'] != 'text':
            continue
        for cover in covering_siblings(plan, leaf, rect_xywh(leaf['global_box'])):
            rows.append({'group_id': leaf['group_id'], 'covered': leaf['source_id'],
                         'cover': cover['source_id'], 'cover_mode': cover['render_mode']})
    return rows


def surface_feedback(plan, diagnostics, source, screenshot):
    """Produces bounded-source-review tasks without page IDs or fixture scopes.

    Required input binding (PNG, metadata, compiled plan, source) is the caller's
    responsibility. Use the original image to adjudicate every request. Source
    contrast at the current box may be unrelated content if geometry is wrong.
    """
    if tuple(plan['canvas']) != source.size or source.size != screenshot.size:
        raise ValueError('VISIBILITY_CANVAS_MISMATCH')
    if diagnostics.get('viewport') != dict(zip(('width', 'height'), plan['canvas'])):
        raise ValueError('VISIBILITY_VIEWPORT_MISMATCH')
    if diagnostics.get('textGeometryTruncated') or len(diagnostics['textGeometry']) >= 400:
        raise ValueError('INCOMPLETE_TEXT_CAPTURE')
    owners = {'uniui-region-'+leaf['key']: leaf for leaf in plan['leaves']}
    if len(owners) != len(plan['leaves']):
        raise ValueError('DUPLICATE_PLAN_KEY')
    requests, skipped = [], []
    for index, node in enumerate(diagnostics['textGeometry']):
        if node.get('textTruncated'):
            raise ValueError('INCOMPLETE_TEXT_LITERAL')
        if not node.get('text', '').strip():
            continue
        pred = pixels(screenshot, node['box'])
        if pred['status'] != 'measured':
            skipped.append({'index': index, 'reason': 'outside_canvas'})
            continue
        if not pred['uniform_exact'] or pred['pixels'] < 4:
            continue
        leaf = owners.get(node.get('ownerTestId'))
        if not leaf or leaf['render_mode'] != 'text' or node['text'] != leaf['text']:
            skipped.append({'index': index, 'reason': 'no_exact_owned_literal'})
            continue
        src = pixels(source, node['box'])
        covers = covering_siblings(plan, leaf, node['box'])
        # Multiple possible occluders are not arbitrarily resolved to one owner.
        if len(covers) == 1:
            c = covers[0]
            overlay = c['node'].get('properties', {}).get('paintLayer') == 'overlay'
            kind = ('declared_overlay_review' if overlay else
                    'chart_order_or_geometry_review' if c['render_mode'] == 'chart' else
                    'surface_boundary_or_order_review')
        elif covers:
            kind = 'multiple_cover_responsibility_review'
        elif rgb(leaf.get('text_style', {}).get('color')) == pred['uniform_color']:
            kind = 'missing_surface_or_foreground_style_review'
        else:
            kind = 'unresolved_visibility_review'
        requests.append({'request_id': leaf['source_id']+':'+str(index), 'kind': kind,
            'status': 'needs_source_review', 'group_id': leaf['group_id'],
            'target_node_id': leaf['source_id'], 'literal': node['text'],
            'page_box_ltrb': list(node['box']),
            'group_origin_page_xy': [leaf['global_box'][i]-leaf['local_box'][i] for i in (0, 1)],
            'review_node_ids': [leaf['source_id'], *[c['source_id'] for c in covers]],
            'possible_covers': [{'id': c['source_id'], 'mode': c['render_mode'],
                'page_box_ltrb': rect_xywh(c['global_box']),
                'declared_role': c['node'].get('properties', {}).get('paintLayer')}
                for c in covers],
            'render_evidence': pred, 'source_same_position_pixels': src,
            'source_contrast_at_same_position': max(src['range_rgb']) >= 16,
            'source_literal_identity_confirmed': False,
            'repair_scope_authorized': False,
            'required_before_patch': ['Independently identify visible source foreground and intended occlusion.',
                'Derive surface responsibility/boundary from source; current boxes are not target truth.',
                'Freeze exact local transaction and allowed pixel scope; preserve all unrelated siblings, literals and art.',
                'Reproduce original control; rollback on failed compilation, target visibility or outside-scope pixel check.']})
    return {'schema': CONTRACT, 'static_wrapper_risks': static_risks(plan),
            'requests': requests, 'skipped': skipped, 'automatic_repairs': 0,
            'source_element_accuracy': None,
            'limits': 'Exact-uniform owned text only, not a recall estimate. Same-group opaque view/chart covers only; '
                'partial coverage, gradients, model-art interiors and cross-group stacking remain unresolved. '
                'DOM and source contrast do not establish source identity or source-correct geometry.'}


def feedback_prompt(context, max_requests=8):
    """Actual opt-in feedback adapter, no implicit calls or changes to old prompts."""
    if context.get('schema') != CONTRACT or not 1 <= max_requests <= 8:
        raise ValueError('INVALID_SURFACE_FEEDBACK_CONTRACT')
    selected = context['requests'][:max_requests]
    return ('\nRASTER-BACKED LOCAL VISIBILITY REVIEW (not an automatic edit):\n'+
        json.dumps({'schema': CONTRACT, 'requests': selected,
                    'total_requests': len(context['requests']),
                    'omitted_requests': len(context['requests'])-len(selected)}, ensure_ascii=False)+
        '\nUse the original source image, never a current DSL box as target truth. '
        'A chart can carry an opaque wrapper. Check chart ordering AND geometry; do not move every label on top. '
        'For ordinary cards check the source card boundary before changing order. '
        'For same-color foreground inspect missing surfaces versus wrong foreground styling; do not blindly recolor '
        'text, copy source bitmap regions or add a guessed full-width band. '
        'Intentional source overlays must remain. Return a local proposal with independent source evidence or abstain. '
        'No page-specific preset, global underlay conversion, sibling deletion, score-based acceptance or automatic patch authorization.\n')
