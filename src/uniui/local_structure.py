"""Opt-in shallow geometry contract; never flattens or repairs model output."""

STRUCTURES=('nested','semantic_leaves_v1')
NESTED_RULE='- Do not flatten dense cards or repeated list items into unrelated siblings.'


def leaf_spec(spec):
    if spec.count(NESTED_RULE)!=1:
        raise ValueError('LOCAL_SPEC_NESTING_CONTRACT_CHANGED')
    return spec.replace(NESTED_RULE,
        '- In semantic_leaves_v1, preserve row/card/tab membership with properties.semantic_item on related leaves. '
        'The existing screen and semantic groups retain the structural hierarchy. Do not create further nested geometry containers inside this group.')


def structure_errors(children, structure):
    if structure not in STRUCTURES:
        raise ValueError('UNKNOWN_LOCAL_STRUCTURE')
    if structure=='nested':return []
    if not isinstance(children,list):return ['LOCAL_LEAVES_ARRAY_REQUIRED']
    errors=[]
    for index,node in enumerate(children):
        if not isinstance(node,dict):
            errors.append(f'{index}:LOCAL_LEAF_OBJECT_REQUIRED');continue
        if 'children' in node and node['children']!=[]:
            errors.append(f'{index}:LOCAL_LEAF_NESTING_FORBIDDEN')
        props=node.get('properties',{})
        if not isinstance(props,dict):
            errors.append(f'{index}:LOCAL_LEAF_PROPERTIES_OBJECT_REQUIRED')
        elif 'semantic_item' in props and (not isinstance(props['semantic_item'],str) or not props['semantic_item'].strip()):
            errors.append(f'{index}:LOCAL_LEAF_SEMANTIC_ITEM_INVALID')
        if isinstance(props,dict) and node.get('type')=='text' and not isinstance(props.get('text'),str):
            errors.append(f'{index}:LOCAL_LEAF_TEXT_LITERAL_REQUIRED')
    return errors
