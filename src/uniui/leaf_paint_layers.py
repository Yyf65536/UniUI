"""Opt-in declared DSL paint layers; never infer a source background role."""
from .group_checkpoints import digest

CONTRACT = 'declared_leaf_paint_layers_v1'
LEVELS = {'underlay': 0, 'content': 1, 'overlay': 2}
POLICY = ('Explicit source-declared sibling paint layers only. Preserve original '
    'IDs/order/geometry/literals/artwork and group stacking. Missing declaration '
    'means content, not inferred underlay. All original gates and repair budgets remain.')


def source_prompt(contract):
    if contract is None:
        return ''
    if contract != CONTRACT:
        raise ValueError('UNKNOWN_LEAF_PAINT_CONTRACT')
    return ('\nDSL PAINT ROLE CONTRACT: '+CONTRACT+'\n'
        'From the source crop, explicitly declare properties.paintLayer for each leaf: '
        'underlay / content / overlay. Use underlay only for a plain container with '
        'backgroundColor that visibly sits behind this group\'s text/artwork. Text, '
        'controls, icons and charts use content. Actual foreground masks, covers or '
        'floating occluders use overlay; do not turn them into underlays merely to '
        'expose text. Keep layered source panels even when listed after their labels. '
        'No style.zIndex or properties.zIndex. Do not move/reorder/delete nodes, '
        'change literals, add source pixels or fix wrong geometry via layers. '
        'These roles persist in canonical repair DSL; a geometry-only patch cannot '
        'change roles. Missing paintLayer defaults to content, never inferred.\n')


def validate_config(config):
    value = config.get('leaf_paint_contract')
    if value is None:
        return None
    if value != CONTRACT:
        raise ValueError('UNKNOWN_LEAF_PAINT_CONTRACT')
    if config.get('execution_codegen') != 'leaf_scaffold_v1':
        raise ValueError('LEAF_PAINT_REQUIRES_LEAF_SCAFFOLD')
    return value


def apply_declared_layers(plan, contract):
    if contract is None:
        return plan
    if contract != CONTRACT:
        raise ValueError('UNKNOWN_LEAF_PAINT_CONTRACT')
    proof = []
    for leaf in plan['leaves']:
        node = leaf['node']
        props, style = node.get('properties', {}), node.get('style', {})
        role = props.get('paintLayer', 'content')
        if not isinstance(role, str) or role not in LEVELS:
            raise ValueError('LEAF_PAINT_ROLE:' + leaf['source_id'])
        if 'zIndex' in style or 'zIndex' in props:
            raise ValueError('LEAF_PAINT_DUAL_ORDER:' + leaf['source_id'])
        if role == 'underlay' and (leaf['type'] != 'container'
                or leaf['render_mode'] != 'view'
                or not isinstance(leaf['decoration'].get('backgroundColor'), str)
                or not leaf['decoration']['backgroundColor'].strip()):
            raise ValueError('LEAF_PAINT_UNDERLAY_REQUIRES_PLAIN_SURFACE:' + leaf['source_id'])
        leaf['paint_z'] = LEVELS[role]
        proof.append({'key': leaf['key'], 'source_id': leaf['source_id'],
            'group_id': leaf['group_id'], 'declared': 'paintLayer' in props,
            'role': role, 'zIndex': LEVELS[role], 'node_sha256': digest(node)})
    plan['paint_layers'] = {'schema': CONTRACT, 'rows': proof,
        'policy': 'Only declared DSL sibling paint layers. No inferred background, '
            'node reordering, geometry/text/art change, source lookup or quality claim. '
            'Group stacking and within-layer input order remain unchanged.'}
    return plan


def opaque_cover_risks(plan):
    """Read-only whole-wrapper occlusion risks, not pixel/visibility proof.

    DOM/text presence and a valid layout are insufficient to rule out coverage.
    Partial, alpha, gradient and arbitrary model art coverage are not inferred.
    Intentional overlays remain risks for human/source review, not auto-repaired.
    """
    rows = []
    leaves = plan['leaves']
    for index, cover in enumerate(leaves):
        fill = cover['decoration'].get('backgroundColor')
        if (cover['render_mode'] != 'view' or not isinstance(fill, str)
                or len(fill) != 7 or not fill.startswith('#')
                or any(c.lower() not in '0123456789abcdef' for c in fill[1:])
                or cover['decoration'].get('opacity', 1) != 1):
            continue
        x, y, w, h = cover['global_box']
        for before, target in enumerate(leaves):
            if target['group_id'] != cover['group_id'] or target['render_mode'] == 'view':
                continue
            if (cover.get('paint_z', 0), index) <= (target.get('paint_z', 0), before):
                continue
            a, b, c, d = target['global_box']
            if x <= a and y <= b and a+c <= x+w and b+d <= y+h:
                rows.append({'cover': cover['source_id'], 'covered': target['source_id'],
                    'group_id': cover['group_id'], 'covered_mode': target['render_mode'],
                    'limits': 'Opaque sibling fully contains the owned wrapper and '
                        'paints later. Intrinsic glyph overflow, intentional overlays '
                        'and source correctness require separate review.'})
    return {'schema': 'opaque_sibling_cover_risk_v1', 'risks': rows,
        'new_api_calls': 0, 'new_renders': 0, 'automatic_repairs': 0}
