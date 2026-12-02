"""Narrow the wire vocabulary to RN component style types; no coercion."""
from copy import deepcopy
from viewport_v3.errors import ContractError, issue
from viewport_v3.contracts import schema_errors
from paper_pipeline_v1_1.requests import request as previous_request
from paper_pipeline_v1_1.stage import validate_response as previous_validate

TEXT_STYLE = {'color','fontSize','lineHeight','fontWeight','fontFamily','textAlign','textDecorationLine'}

def forbidden(kind):
    return TEXT_STYLE - ({'color'} if kind == 'checkbox' else set()) if kind not in ('text','input','icon') else set()

def check_style_kind(kind, style, ident):
    bad = sorted(set(style) & forbidden(kind))
    if bad:
        raise ContractError([issue('typed_backend','STYLE_COMPONENT_TYPE', '/nodes/'+ident+'/style/'+k,
            'Text style only on text/input/icon; checkbox.color addresses its mark', style[k]) for k in bad])

def narrow(schema):
    out=deepcopy(schema)
    defs=out.get('$defs',{})
    for definition in list(defs.values()):
        for variant in definition.get('anyOf',[]):
            props=variant.get('properties',{})
            kinds=props.get('kind',{}).get('enum',[])
            if not kinds or 'style' not in props:continue
            style=props['style']
            if '$ref' in style:style=deepcopy(defs[style['$ref'].split('/')[-1]])
            for key in forbidden(kinds[0]):style['properties'].pop(key,None)
            props['style']=style
    for shape in out.get('properties',{}).get('groups',{}).get('properties',{}).values():
        for key in TEXT_STYLE:shape.get('properties',{}).get('style',{}).get('properties',{}).pop(key,None)
    return out

def request(model,kind,entry,groups,images,shallow=None,background=None,repair=None,*,source_advances=None):
    body,bindings=previous_request(model,kind,entry,groups,images,shallow,background,repair,source_advances=source_advances)
    if kind=='local':
        schema=narrow(body['text']['format']['schema']);body['text']['format']['schema']=schema
        variants=schema['$defs']['node']['anyOf']
        fields={v['properties']['kind']['enum'][0]:sorted(v['properties']) for v in variants}
        body['input'][0]['content'].append(dict(type='input_text',text=
            'TYPE CONTRACT. Emit only fields declared for the selected kind. Do not put placeholder/text on a container or icon; visible labels are text children and editable fields are input nodes. Do not omit content to satisfy this rule. Checkbox style.color is its check-mark ink; other container styles cannot contain font/color/text properties. Required group IDs: '+str([g['id'] for g in groups])+'. Per-kind field inventory: '+str(fields)))
    return body,bindings

def validate_response(text,kind,entry,groups,shallow=None,background=None):
    value,report=previous_validate(text,kind,entry,groups,shallow,background)
    if kind=='local' and report['pipeline_valid']:
        from viewport_v8.owned_root_wire import schema
        errors=schema_errors(value,narrow(schema(groups,entry)),'typed_wire')
        if errors:report.update(pipeline_valid=False,raw_wire_valid=False,issues=errors,failure_phase='component_style_type')
    return value,report
