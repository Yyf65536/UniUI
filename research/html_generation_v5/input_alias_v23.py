"""Remove only an identical duplicate of the declared input placeholder color."""
from copy import deepcopy


def normalize(value):
    result=deepcopy(value);changes=[]
    if not isinstance(result,dict) or not isinstance(result.get('nodes'),list):return result,changes
    for i,node in enumerate(result['nodes']):
        if not isinstance(node,dict) or node.get('kind')!='input' or not isinstance(node.get('style'),dict):continue
        style=node['style'];key='placeholderColor'
        if key in node and key in style and type(node[key]) is str and node[key]==style[key]:
            before=style.pop(key)
            changes.append(dict(path=f'/nodes/{i}/style/{key}',operation='remove_identical_input_property_duplicate',
                retained_path=f'/nodes/{i}/{key}',retained_value=before))
    return result,changes
