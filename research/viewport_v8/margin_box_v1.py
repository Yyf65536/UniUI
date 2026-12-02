"""Correct a full-width container's margin-box overflow, never its content.

One measured allocation, not a whole-group spacing multiplier. Only nested
row/column containers under a column parent are eligible. Child text/asset/
control styles, margins, padding and source ownership are left untouched.
Rerender is mandatory: narrower containers may expose real wrapping/capacity
failures; this does not claim those failures are solved.
"""
from copy import deepcopy
import math


def repair(local, entry, rendered):
    out = deepcopy(local)
    geo = {x['id']: x['box'] for x in rendered['diagnostics']['dslGeometry']}
    boxes = {g['id']: g['box'] for g in entry['preflight']['groups']}
    changes = []
    skipped = []

    def numeric(value):
        return type(value) in (int, float) and math.isfinite(value)

    def walk(parent, gid):
        ps = parent.get('style', {})
        pb = geo.get(parent['id'])
        for node in parent.get('children', []):
            style = node.get('style', {})
            nb = geo.get(node['id'])
            left, right = style.get('marginLeft', 0), style.get('marginRight', 0)
            eligible = (parent['kind'] == 'column' and node['kind'] in ('row', 'column')
                        and node.get('children') and style.get('width') == '100%'
                        and pb is not None and nb is not None
                        and numeric(left) and numeric(right) and left >= 0 and right >= 0
                        and left + right > 0
                        and not any(k in style for k in ('minWidth', 'maxWidth', 'alignSelf')))
            if eligible:
                border = ps.get('borderWidth', 0)
                pad_l = ps.get('paddingLeft', ps.get('padding', 0))
                pad_r = ps.get('paddingRight', ps.get('padding', 0))
                if not all(numeric(v) and v >= 0 for v in (border, pad_l, pad_r)):
                    skipped.append({'group': gid, 'node': node['id'], 'reason': 'unresolved parent box'})
                    continue
                content_left, content_right = pb[0] + border + pad_l, pb[2] - border - pad_r
                inner = content_right - content_left
                width = math.floor((inner - left - right) * 64) / 64
                # A stale or otherwise constrained width must not be inferred
                # as this specific percent-plus-margin error.
                if abs((nb[2] - nb[0]) - inner) > 1/64 or width <= 0:
                    skipped.append({'group': gid, 'node': node['id'], 'reason': 'not an unconstrained full-width margin-box conflict'})
                    continue
                ownership = boxes[gid]
                if content_left + left < ownership[0] or content_right - right > ownership[2]:
                    skipped.append({'group': gid, 'node': node['id'], 'reason': 'parent allocation itself lies outside source ownership'})
                    continue
                style['width'] = width
                changes.append({'group': gid, 'node': node['id'], 'field': 'width',
                                'before': '100%', 'after': width,
                                'parent': parent['id'], 'parent_content_box_x': [content_left, content_right],
                                'measured_before_width': nb[2] - nb[0],
                                'preserved_horizontal_margins': [left, right],
                                'source_ownership': ownership,
                                'reason': '100% width plus outside margins exceeds parent content width'})
                # Descendant measurements belong to the old allocation.
                # Do not compound guessed fixes using stale geometry.
                continue
            walk(node, gid)

    for group in out['locals']:
        walk(group['root'], group['group_id'])
    restored = deepcopy(out)

    def undo(node):
        for change in changes:
            if node['id'] == change['node']:
                node['style'][change['field']] = change['before']
        for child in node.get('children', []):
            undo(child)

    for group in restored['locals']:
        undo(group['root'])
    assert restored == local, 'NON_CONTAINER_WIDTH_MUTATION'
    return out, {'changes': changes, 'skipped': skipped, 'exact_undo_pass': True,
                 'new_api_calls': 0, 'all_leaf_styles_content_actions_order_preserved': True,
                 'all_spacing_preserved': True, 'source_boxes_and_thresholds_unchanged': True,
                 'not_in_frozen_study': True, 'requires_render_and_source_position_measurement': True,
                 'source_card_boundary_accuracy_not_inferred_from_parent_fit': True}
