"""Project existing source-envelope constraints into the generation schema.

The canonical validator remains authoritative. No response is rewritten here.
This moves known root bounds and non-occluding fill rules into the model's
input contract, instead of describing them only in prose after generation.
"""
from copy import deepcopy
from .flat_wire import schema as flat_schema


def schema(groups, entry):
    result = flat_schema(groups)
    transparent = {layer['node']['id'] for layer in entry['preflight']['topology']['layers']
                   if layer['relation'] == 'non_occluding'}
    for group in groups:
        gid = group['id']
        shape = result['properties']['groups']['properties'][gid]
        root_style = deepcopy(result['$defs']['style'])
        for axis, key in ((0, 'width'), (1, 'height')):
            limit = group['box'][axis + 2] - group['box'][axis]
            value = root_style['properties'][key]
            for variant in value.get('anyOf', [value]):
                if variant.get('type') == 'number':
                    # Exactly the existing pre_render tolerance; margin sums
                    # still require semantic validation and measured geometry.
                    variant['maximum'] = limit + 1
            value['description'] = ('Group-local extent, not a canvas right/bottom coordinate. '
                                    f'Source extent {limit}; size plus margins must fit with existing 1px tolerance.')
        if gid in transparent:
            root_style['properties'].pop('backgroundColor')
            style_name = gid + '_unfilled_style'
            node_name = gid + '_unfilled_node'
            node_style = deepcopy(result['$defs']['style'])
            node_style['properties'].pop('backgroundColor')
            result['$defs'][style_name] = node_style
            node = deepcopy(result['$defs']['node'])
            for variant in node['anyOf']:
                style = variant['properties']['style']
                if '$ref' in style:
                    variant['properties']['style'] = {'$ref': '#/$defs/' + style_name}
                else:
                    style['properties'].pop('backgroundColor', None)
            result['$defs'][node_name] = node
            shape['properties']['nodes']['items'] = {'$ref': '#/$defs/' + node_name}
        shape['properties']['style'] = root_style
    return result
