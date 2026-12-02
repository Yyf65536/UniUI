"""Independent property checks for an opt-in JSON-object DSL protocol.

No coercion: report all independently testable property errors before deciding
whether a geometry-only repair is sufficient. Actual layout validation remains
authoritative; no bad coordinates or chart data are silently fixed here.
"""
from copy import deepcopy
import json
import re
from uniui.chart_geometry import validate_chart
from uniui.inline_text_runs import validate_text_runs


def object_output_mode(content_contract, geometry_repair, contract=None):
    if contract not in (None, 'json_object_v1', 'json_object_v2'):
        raise ValueError('UNKNOWN_LOCAL_OBJECT_CONTRACT')
    if contract and content_contract != 'source_execution_v2':
        raise ValueError('LOCAL_OBJECT_REQUIRES_INVENTORY_ENVELOPE')
    return bool(geometry_repair or contract in ('json_object_v1', 'json_object_v2'))


def parse_unique_json(response):
    """Never let JSON's last-key-wins semantics silently erase DSL content."""
    fenced=re.search(r'```(?:json)?\s*([\s\S]*?)\s*```',response)
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:
                raise ValueError('DUPLICATE_JSON_KEY:'+key+
                    ' — emit this key exactly once in its object, retaining the intended complete source content; never overwrite it with an empty array.')
            result[key]=value
        return result
    def invalid_constant(value):
        raise ValueError('NONFINITE_JSON_VALUE:'+value)
    return json.loads((fenced.group(1) if fenced else response).strip(),
                      object_pairs_hook=unique,parse_constant=invalid_constant)


def normalize_envelope_metadata(value):
    """Strip ONLY a known API-format annotation; no leaf/content correction."""
    result=deepcopy(value);edits=[]
    if (isinstance(result,dict) and set(result)=={'type','inventory','children'}
            and result['type']=='json_object'):
        del result['type']
        edits=[{'field':'type','removed':'json_object','reason':'API response_format metadata is not a DSL field'}]
    return result,edits


def object_prompt(prompt):
    """Unify the legacy template with the opt-in source envelope, not override twice."""
    old='Return a JSON array of direct visual children.'
    if prompt.count(old)!=1:raise ValueError('OBJECT_PROMPT_TEMPLATE_CHANGED')
    prompt=prompt.replace(old,'Return one JSON object with exactly inventory and children; children is the array of direct visual leaves.')
    prompt=prompt.replace('This stage OVERRIDES the initial array-only response format. ', '')
    return prompt+('\nAUTHORITATIVE RESPONSE CONTRACT: exactly one JSON object with inventory and children arrays. '
        'Do not add top-level type/json_object, comments, or other API-format metadata. '
        'Every key at EVERY nesting level must occur exactly once. In chartGeometry, emit polylines once and rects once; '
        'never append a second empty rects after a populated rects. At least one observed primitive is required per chart. '
        'Do not remove visible source content merely to pass validation.\n')


def independent_property_errors(children, *, actionable=False):
    errors=[]
    if not isinstance(children,list):return ['LOCAL_PROPERTIES_CHILDREN_ARRAY']
    for index,node in enumerate(children):
        if not isinstance(node,dict):
            errors.append(f'LOCAL_PROPERTIES_NODE:{index}');continue
        props=node.get('properties',{})
        if not isinstance(props,dict):
            errors.append(f'LOCAL_PROPERTIES_OBJECT:{index}');continue
        identity=str(node.get('id',index))
        if 'chartGeometry' in props:
            try:validate_chart(props['chartGeometry'])
            except (ValueError,TypeError,KeyError,OverflowError) as exc:
                detail=' (v1 requires version,polylines,rects; each line requires points,color,width)'
                if actionable and str(exc)=='CHART_PRIMITIVE_COUNT':
                    chart=props['chartGeometry']
                    counts={k:len(chart[k]) if isinstance(chart.get(k),list) else 'not_array'
                            for k in ('polylines','rects')}
                    detail+=' Observed counts='+json.dumps(counts)+'. Total must be 1..180. Reconstruct the visible primitives from the crop, not an empty placeholder.'
                errors.append('LOCAL_PROPERTIES_CHART:'+identity+':'+str(exc)+detail)
        if 'textRuns' in props:
            try:validate_text_runs(props.get('text'),props['textRuns'])
            except (ValueError,TypeError,KeyError) as exc:
                errors.append('LOCAL_PROPERTIES_TEXT_RUNS:'+identity+':'+str(exc))
        if 'textFlow' in props and props['textFlow'] not in ('single_line','wrap'):
            errors.append('LOCAL_PROPERTIES_TEXT_FLOW:'+identity)
    return errors
