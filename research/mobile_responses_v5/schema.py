"""Reversible optional-field transport for provider all-properties-required mode.

Only an explicitly absent optional field is encoded as null. Non-null values,
required fields, arrays, node counts and all original constraints remain exact.
Unknown fields never disappear during decoding. No malformed JSON recovery.
"""
import json
from copy import deepcopy
from jsonschema import Draft202012Validator
from viewport_v3_live.client import TerminalBatch

def native_schema(original):
    result=deepcopy(original)
    def visit(n):
        if not isinstance(n,dict):return
        if not any(k in n for k in ('type','anyOf','$ref')):
            assert n.get('enum') and all(type(x) is str for x in n['enum']),'UNSUPPORTED_SCHEMA_SHAPE'
            n['type']='string'
        for child in n.get('$defs',{}).values():visit(child)
        for child in n.get('anyOf',[]):visit(child)
        if isinstance(n.get('items'),dict):visit(n['items'])
        if n.get('type')=='object':
            assert n.get('additionalProperties') is False,'OPEN_OBJECT_NOT_SUPPORTED'
            required=set(n.get('required',[]))
            for key,child in n['properties'].items():
                visit(child)
                if key not in required:n['properties'][key]={'anyOf':[child,{'type':'null'}]}
            n['required']=list(n['properties'])
        if isinstance(n.get('type'),list):
            kinds=n.pop('type');copy=deepcopy(n);n.clear();n['anyOf']=[dict(copy,type=k) for k in kinds]
    visit(result);return result

def transform(value,original,encode=False):
    definitions=original.get('$defs',{});native_defs=native_schema(original).get('$defs',{})
    def valid(v,s,defs):return Draft202012Validator(dict(s,**{'$defs':defs})).is_valid(v)
    def walk(v,s):
        if '$ref' in s:return walk(v,definitions[s['$ref'].split('/')[-1]])
        if 'anyOf' in s:
            for branch in s['anyOf']:
                candidate=branch if encode else native_schema(dict(branch,**{'$defs':definitions}))
                if valid(v,candidate,definitions if encode else native_defs):return walk(v,branch)
            raise ValueError('NO_UNION_BRANCH')
        if s.get('type')=='object':
            assert isinstance(v,dict) and set(v)<=set(s['properties']),'UNKNOWN_OBJECT_FIELD'
            out={};required=set(s.get('required',[]))
            for k,shape in s['properties'].items():
                if encode and k not in v:
                    assert k not in required,'MISSING_REQUIRED_FIELD';out[k]=None;continue
                if k not in v:raise ValueError('NATIVE_REQUIRED_FIELD_MISSING')
                if not encode and k not in required and v[k] is None:
                    assert not valid(None,shape,definitions),'AMBIGUOUS_OPTIONAL_NULL'
                    continue
                out[k]=walk(v[k],shape)
            return out
        if s.get('type')=='array':return [walk(x,s['items']) for x in v]
        return deepcopy(v)
    result=walk(value,original)
    return result

def encode_value(value,original):
    Draft202012Validator(original).validate(value)
    out=transform(value,original,True);Draft202012Validator(native_schema(original)).validate(out)
    return out

def canonicalize(value, original):
    """Decode only declared optional-null absence; preserve all violations.

    The canonical validator, rather than transport strictness, decides stage
    success. Missing required fields, unknown fields (even null), invalid types
    and enums remain visible to the unchanged canonical validation/correction.
    """
    definitions=original.get('$defs',{})
    def deref(s):
        return deref(definitions[s['$ref'].split('/')[-1]]) if '$ref' in s else s
    def matches(v,s):
        s=deref(s);kind=s.get('type')
        if isinstance(kind,list):return any(matches(v,dict(s,type=k)) for k in kind)
        return {'object':isinstance(v,dict),'array':isinstance(v,list),'string':isinstance(v,str),'number':type(v) in (int,float),'integer':type(v) is int,'boolean':type(v) is bool,'null':v is None}.get(kind,False)
    def walk(v,s):
        s=deref(s)
        if 'anyOf' in s:
            shapes=[deref(b) for b in s['anyOf']]
            if isinstance(v,dict) and 'kind' in v:
                candidates=[b for b in shapes if v['kind'] in b.get('properties',{}).get('kind',{}).get('enum',[])]
            else:candidates=[b for b in shapes if matches(v,b)]
            if len(candidates)==1:return walk(v,candidates[0])
            return deepcopy(v)
        if s.get('type')=='object' and isinstance(v,dict):
            out={};required=set(s.get('required',[]));props=s['properties']
            for k,x in v.items():
                if k not in props:out[k]=deepcopy(x);continue
                shape=props[k]
                accepts_null=Draft202012Validator(dict(shape,**{'$defs':definitions})).is_valid(None)
                if k not in required and x is None and not accepts_null:continue
                out[k]=walk(x,shape)
            return out
        if s.get('type')=='array' and isinstance(v,list):return [walk(x,s['items']) for x in v]
        return deepcopy(v)
    return walk(value,original)

def decode_text(text,original):
    # Syntax violations must reach the original stage validator and consume the
    # original one-correction allowance, not masquerade as transport failures.
    try:value=json.loads(text)
    except (json.JSONDecodeError,TypeError):return text
    decoded=canonicalize(value,original)
    return json.dumps(decoded,ensure_ascii=False,separators=(',',':'))


def prune_unused_definitions(schema):
    """Remove only unreachable $defs, preserving the accepted instance language."""
    result=deepcopy(schema);definitions=result.get('$defs',{});reachable=set()
    def refs(node):
        if isinstance(node,dict):
            if '$ref' in node:
                ref=node['$ref'];assert ref.startswith('#/$defs/') and ref.count('/')==2,'UNSUPPORTED_REFERENCE_SCOPE'
                name=ref.split('/')[-1];assert name in definitions;reachable.add(name)
            for k,v in node.items():
                if k!='$defs':refs(v)
        elif isinstance(node,list):
            for x in node:refs(x)
    refs(result)
    while True:
        before=reachable.copy()
        for key in before:refs(definitions[key])
        if reachable==before:break
    if definitions:
        result['$defs']={k:v for k,v in definitions.items() if k in reachable}
        if not result['$defs']:result.pop('$defs')
    return result
