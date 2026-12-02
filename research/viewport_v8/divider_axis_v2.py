"""Prospective divider-axis repair; frozen study continues using v1.

Adds leading dividers with a fixed-height content branch, and explicit
full-width sibling stacks ending/starting in a horizontal divider. Only the
root axis and its shallow layout declaration change. Runtime geometry and
source-position acceptance remain mandatory; no success is inferred here.
"""
from copy import deepcopy
from .divider_axis import repair as previous


def repair(shallow, local, entry):
    sh, out, prior = previous(shallow, local, entry)
    additions = []
    boxes = {g['id']: g['box'] for g in entry['preflight']['groups']}
    plans = {g['id']: g for g in sh['groups']}

    def numeric(v):
        return type(v) in (int, float)

    def full(value, width):
        return value == '100%' or numeric(value) and abs(value - width) < .001

    def no_flex_resize(style):
        return all(style.get(k, 0) == 0 for k in ('flex', 'flexGrow', 'flexShrink')) and 'flexBasis' not in style

    def divider(node, width):
        s = node.get('style', {})
        return (node['kind'] == 'separator' and full(s.get('width'), width)
                and numeric(s.get('height')) and 0 < s['height'] <= 2 and bool(s.get('backgroundColor')))

    def vertical_spacing(s):
        return s.get('marginTop', 0) + s.get('marginBottom', 0)

    for item in out['locals']:
        gid = item['group_id']; root = item['root']; children = root.get('children', [])
        if root['kind'] != 'row' or len(children) < 2:
            continue
        rs = root.get('style', {}); box = boxes[gid]
        width = box[2] - box[0] - rs.get('paddingLeft', rs.get('padding', 0)) - rs.get('paddingRight', rs.get('padding', 0)) - 2 * rs.get('borderWidth', 0)
        if width <= 0 or not all(no_flex_resize(n.get('style', {})) for n in children):
            continue
        if any(n.get('style', {}).get(k, 0) for n in children for k in ('marginLeft', 'marginRight')):
            continue
        reason = None; required_height = None
        if len(children) == 2 and divider(children[0], width) and children[1]['kind'] in ('row', 'column'):
            ds, cs = children[0]['style'], children[1].get('style', {})
            # Missing width stretches only under the default/stretch cross-axis
            # alignment and without other explicit width constraints.
            stretched = (cs.get('width') is None and rs.get('alignItems', 'stretch') == 'stretch'
                         and cs.get('alignSelf', 'auto') in ('auto', 'stretch')
                         and not any(k in cs for k in ('minWidth', 'maxWidth')))
            if (full(cs.get('width'), width) or stretched) and numeric(cs.get('height')) and cs['height'] > 0:
                required_height = ds['height'] + cs['height'] + vertical_spacing(ds) + vertical_spacing(cs)
                required_height += rs.get('paddingTop', rs.get('padding', 0)) + rs.get('paddingBottom', rs.get('padding', 0))
                required_height += rs.get('gap', 0) + 2 * rs.get('borderWidth', 0)
                if required_height <= box[3] - box[1] + 1:
                    reason = 'leading_full_width_horizontal_divider_and_fixed_height_content'
        if reason is None and all(full(n.get('style', {}).get('width'), width) for n in children):
            if divider(children[0], width) or divider(children[-1], width):
                reason = 'explicit_nonshrinking_full_width_siblings_with_horizontal_edge_divider'
        if reason is None:
            continue
        root['kind'] = 'column'; plans[gid]['layout'] = 'column'
        additions.append({'group': gid, 'node': root['id'], 'before': 'row', 'after': 'column',
            'reason': reason, 'source_inner_width': width, 'explicit_required_height': required_height,
            'source_height': box[3] - box[1], 'source_position_and_geometry_pending': True})

    # Undo only the permitted axis edits and prove exact payload/order/style
    # preservation, including all fonts, controls and artwork footprints.
    restored, restored_sh = deepcopy(out), deepcopy(sh)
    all_changes = prior['changes'] + additions
    for change in all_changes:
        gid = change['group']
        next(x for x in restored['locals'] if x['group_id'] == gid)['root']['kind'] = 'row'
        original_plan = next(x for x in shallow['groups'] if x['id'] == gid)
        next(x for x in restored_sh['groups'] if x['id'] == gid)['layout'] = original_plan['layout']
    assert restored == local and restored_sh == shallow, 'NON_AXIS_CONTENT_CHANGE'
    return sh, out, {'changes': all_changes, 'new_cases': additions,
        'all_other_styles_content_actions_order_unchanged': True,
        'source_boxes_and_acceptance_thresholds_unchanged': True,
        'new_api_calls': 0, 'geometry_and_source_positions_require_render_validation': True,
        'frozen_study_pipeline_modified': False}
