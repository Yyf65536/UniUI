"""Opt-in source inventory, early executable validation and explicit aliases.

Inventory references are mechanically checked; their visual completeness is
MODEL-REPORTED, not human ground truth. No source item is invented or deleted by
the program. Old list-only/v1 protocols are unchanged.
"""
from copy import deepcopy


WEIGHTS = {'thin':'100', 'extralight':'200', 'light':'300', 'regular':'400',
           'medium':'500', 'semibold':'600', 'extrabold':'800', 'black':'900'}


def normalize_weights(children):
    result = deepcopy(children); changes = []
    for node in result:
        for location in ('style', 'properties'):
            obj = node.get(location, {})
            if not isinstance(obj, dict): continue
            val = obj.get('fontWeight')
            if isinstance(val, str) and val.lower() in WEIGHTS:
                mapped = WEIGHTS[val.lower()]
                obj['fontWeight'] = mapped
                changes.append({'node_id':node['id'], 'field':location+'.fontWeight',
                                'before':val, 'after':mapped})
    return result, changes


def inventory_warnings(children, inventory):
    nodes={n['id']:n for n in children}
    covered=set(); warnings=[]
    for index,item in enumerate(inventory):
        if (not isinstance(item,dict) or set(item)!={'item','leaf_ids'} or
                not isinstance(item.get('item'),str) or not item['item'].strip() or
                not isinstance(item.get('leaf_ids'),list)):
            warnings.append({'item_index':index,'issue':'malformed_inventory_metadata'});continue
        ids=item['leaf_ids']
        valid=[i for i in ids if isinstance(i,str) and i in nodes]
        missing=[i for i in ids if not isinstance(i,str) or i not in nodes]
        covered.update(valid)
        if not valid or missing:
            warnings.append({'item_index':index,'issue':'inventory_reference_missing',
                             'missing_references':missing})
    if set(nodes)-covered:
        warnings.append({'issue':'leaves_not_listed_in_inventory','leaf_ids':sorted(set(nodes)-covered)})
    return warnings


def unpack_inventory(response, *, advisory=False):
    if not isinstance(response, dict) or set(response) != {'inventory', 'children'}:
        raise ValueError('SOURCE_INVENTORY_ENVELOPE')
    children, inventory = response['children'], response['inventory']
    if not isinstance(children, list) or not isinstance(inventory, list):
        raise ValueError('SOURCE_INVENTORY_ARRAYS')
    nodes = {n['id']:n for n in children if isinstance(n, dict) and isinstance(n.get('id'), str)}
    if len(nodes) != len(children): raise ValueError('SOURCE_INVENTORY_LEAF_IDS')
    if advisory:
        # Only auxiliary references are advisory. Invalid/missing children,
        # duplicate IDs, geometry and executable leaf schemas remain hard gates.
        # Preserve inventory verbatim for review; never fabricate links/content.
        return children, inventory
    covered = set()
    for item in inventory:
        if not isinstance(item, dict) or set(item) != {'item', 'leaf_ids'}:
            raise ValueError('SOURCE_INVENTORY_ITEM_SCHEMA')
        ids = item['leaf_ids']
        if (not isinstance(item['item'], str) or not item['item'].strip() or
                not isinstance(ids, list) or not ids or
                any(not isinstance(i, str) or i not in nodes for i in ids)):
            raise ValueError('SOURCE_INVENTORY_UNEXECUTED_ITEM')
        covered.update(ids)
    if set(nodes)-covered:
        raise ValueError('SOURCE_INVENTORY_UNASSIGNED_LEAVES:'+','.join(sorted(set(nodes)-covered)))
    return children, inventory


def executable_errors(children, parent, *, paint_contract=None,text_delegate_contract=None):
    """Run the real leaf compiler's schema gate immediately after each group."""
    from .canvas import Canvas
    from .leaf_execution import build_leaf_plan
    from .grouping import namespace_children
    # Use a complete synthetic validation root only; never write this as output.
    width, height = parent['style']['width'], parent['style']['height']
    canvas = Canvas(width, height, width, height)
    group = deepcopy(parent); group['style']['offset'] = [0,0]
    group['children'] = namespace_children(deepcopy(children), parent['id'],text_delegate_contract=text_delegate_contract)
    # IDs become namespaced later in the real pipeline. Avoid synthetic collisions.
    used = {n.get('id') for n in children} | {parent['id']}
    rid = 'schema_root'
    while rid in used: rid += '_'
    root = {'id':rid, 'type':'screen', 'style':{'width':width, 'height':height,
            'offset':[0,0], 'backgroundColor':'#ffffff'}, 'children':[group]}
    try:
        build_leaf_plan(root, canvas, style_contract='deterministic_opacity_v2', paint_contract=paint_contract)
        return []
    except (ValueError, TypeError, KeyError) as exc:
        return ['LOCAL_EXECUTABLE_SCHEMA:'+str(exc)]


def executable_schema_errors(children, parent, *, paint_contract=None,text_delegate_contract=None):
    """Diagnostic only: leaf bounds stay errors and no render plan is exposed."""
    from .canvas import Canvas
    from .leaf_execution import diagnose_leaf_schema
    from .grouping import namespace_children
    width,height=parent['style']['width'],parent['style']['height']
    group=deepcopy(parent);group['style']['offset']=[0,0]
    group['children']=namespace_children(deepcopy(children),parent['id'],text_delegate_contract=text_delegate_contract)
    used={n.get('id') for n in children}|{parent['id']};rid='schema_root'
    while rid in used:
        rid += "_"
    root={'id':rid,'type':'screen','style':{'width':width,'height':height,
        'offset':[0,0],'backgroundColor':'#ffffff'},'children':[group]}
    return diagnose_leaf_schema(root,Canvas(width,height,width,height),
        style_contract='deterministic_opacity_v2', paint_contract=paint_contract)
