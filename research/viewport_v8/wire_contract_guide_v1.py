"""Compact, schema-checked production examples; never an output repair."""
from copy import deepcopy
import json
from viewport_v3.contracts import schema_errors


def guide(schema):
    examples = {}
    for variant in schema['$defs']['node']['anyOf']:
        kind = variant['properties']['kind']['enum'][0]
        node = {'id':'example_'+kind, 'kind':kind, 'role':'example only', 'style':{}, 'parent':'root'}
        values = {'text':'SOURCE TEXT', 'layout':'row', 'action':None, 'disabled':None,
            'placeholder':None, 'value':None, 'placeholderColor':None, 'keyboardType':None,
            'secureTextEntry':None, 'checked':None, 'icon':'search'}
        for key in variant['required']:
            if key not in node:
                assert key in values, ('UNSUPPORTED_NEW_REQUIRED_FIELD',kind,key)
                node[key] = values[key]
        if kind in ('text','input','icon'):
            node['style'] = {'fontSize':14,'lineHeight':18,'color':'#000000'}
        check = deepcopy(variant);check['$defs'] = schema['$defs']
        assert not schema_errors(node,check,'example'), (kind,node)
        examples[kind] = {'required':variant['required'],
            'allowed_fields':list(variant['properties']), 'example':node}
    root_styles = {gid:list(shape['properties']['style']['properties'])
        for gid,shape in schema['properties']['groups']['properties'].items()}
    # Validate examples against every group-specific variant as well (unfilled
    # overlay groups must never accidentally receive background fills).
    for shape in schema['properties']['groups']['properties'].values():
        ref = shape['properties']['nodes']['items']['$ref'].split('/')[-1]
        for variant in schema['$defs'][ref]['anyOf']:
            kind = variant['properties']['kind']['enum'][0]
            check = deepcopy(variant);check['$defs'] = schema['$defs']
            assert not schema_errors(examples[kind]['example'],check,'group_example')
    style = schema['$defs']['style']['properties']
    return {'purpose':'Field placement examples only, not content or typography defaults.',
        'envelope_fields':list(schema['properties']), 'node_kinds':examples,
        'root_allowed_style_fields_by_group':root_styles,
        'justifyContent_values':style['justifyContent']['enum'],
        'numeric_nonnegative_fields':[k for k,v in style.items() if v.get('minimum') == 0],
        'color_rule':style['color']['pattern'],
        'rules':[
            'Each JSON object key occurs once. Consolidate all intended style properties before serialization; do not append duplicate keys.',
            'Text belongs on its text node; icon belongs on its icon node, never inside style. Do not create side tables such as texts or rootGroups.',
            'Required nullable fields must be present; null is allowed only where the schema permits it. Do not attach button-only fields to icon or text nodes.',
            'Use only the enumerated styles and values. Negative margins, position, transform and space-evenly are not in this DSL.',
            'Use source-derived nested rows/columns, nonnegative padding/gap/margins and explicit semantic button containers. Do not replace an invalid property by dropping source content.',
            'Source-owned root dimensions and offsets are supplied by the host. Full-width stacked branches and horizontal separators need a column inside the existing ownership; preserve every branch.',
            'Example text, sizes, colors and IDs are illustrative. Infer all actual content, initial typography, footprints and positions from the source; do not copy example defaults.',
            'A correction must recheck the complete response against all kinds and styles, not only the first reported field. No extra correction calls are granted.'
        ]}


def attach(body):
    result = deepcopy(body)
    result['input'][0]['content'].append({'type':'input_text',
        'text':'WIRE_CONTRACT_GUIDE='+json.dumps(guide(result['text']['format']['schema']),ensure_ascii=False,separators=(',',':'))})
    assert result['text'] == body['text']
    return result
