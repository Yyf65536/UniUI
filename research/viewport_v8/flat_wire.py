"""Flat transport for hierarchical DSL, with unchanged canonical validation.

Parent references encode the real tree. Order in each parent's subsequence is
child order. No coercion, guessed JSON completion, deletion, or CSS acceptance.
"""
from copy import deepcopy
from viewport_v3.errors import ContractError,issue
from viewport_v3_live.wire import verify_wire,ID
from viewport_v5.map_wire import local_schema as nested_schema,lower_local as lower_nested
from viewport_v3.contracts import schema_errors

def schema(groups):
    s=deepcopy(nested_schema(groups))
    for variant in s['$defs']['node']['anyOf']:
        props=variant['properties'];props.pop('children',None)
        variant['required']=[k for k in variant['required'] if k!='children']
        props['parent']=deepcopy(ID);variant['required'].append('parent')
    for group in s['properties']['groups']['properties'].values():
        group['properties']['nodes']={'type':'array','minItems':1,'maxItems':249,'items':{'$ref':'#/$defs/node'}}
        del group['properties']['children']
        group['required']=['style','nodes']
    return s

def fail(code,path,expected,actual):
    raise ContractError([issue('flat_wire',code,path,expected,actual)])

def diagnose(value,groups):
    full=schema(groups);envelope=deepcopy(full);issues=[]
    for group in envelope['properties']['groups']['properties'].values():
        group['properties']['nodes']['items']={}
    issues.extend(schema_errors(value,envelope,'flat_wire'))
    variants={v['properties']['kind']['enum'][0]:v for v in full['$defs']['node']['anyOf']}
    if not isinstance(value,dict) or not isinstance(value.get('groups'),dict):return issues
    for gid,g in value['groups'].items():
        if not isinstance(g,dict) or not isinstance(g.get('nodes'),list):continue
        for i,node in enumerate(g['nodes']):
            path=f'/groups/{gid}/nodes/{i}'
            if not isinstance(node,dict) or node.get('kind') not in variants:
                issues.append(issue('flat_wire','NODE_KIND',path+'/kind',sorted(variants),node.get('kind') if isinstance(node,dict) else node));continue
            selected=deepcopy(variants[node['kind']]);selected['$defs']=full['$defs']
            for e in schema_errors(node,selected,'flat_wire'):
                e['path']=path+e['path'];issues.append(e)
    return issues

def expand(value,groups):
    errors=diagnose(value,groups)
    if errors:raise ContractError(errors)
    verify_wire(value,schema(groups));out={'groups':{}}
    for gid,g in value['groups'].items():
        nodes={};children={'root':[]};parents={}
        for i,n in enumerate(g['nodes']):
            ident=n['id'];path=f'/groups/{gid}/nodes/{i}'
            if ident=='root' or ident in nodes:fail('DUPLICATE_OR_RESERVED_ID',path+'/id','unique non-root ID',ident)
            nodes[ident]=deepcopy(n);parents[ident]=n['parent']
            nodes[ident].pop('parent');children.setdefault(n['parent'],[]).append(ident)
        for ident,parent in parents.items():
            if parent!='root' and parent not in nodes:fail('UNKNOWN_PARENT',f'/groups/{gid}/{ident}/parent','declared ID or root',parent)
            if parent in nodes and nodes[parent]['kind'] not in ('row','column','button'):
                fail('LEAF_HAS_CHILD',f'/groups/{gid}/{ident}/parent','container parent',parent)
        # Validate every node, including disconnected cycles; avoid recursive
        # expansion of hostile deep input before the canonical depth check.
        for ident in nodes:
            seen=set();current=ident;depth=0
            while current!='root':
                if current in seen:fail('PARENT_CYCLE',f'/groups/{gid}/{ident}','acyclic tree',current)
                seen.add(current);depth+=1
                if depth>10:fail('DEPTH_LIMIT',f'/groups/{gid}/{ident}','canonical depth<=10',depth)
                current=parents[current]
        def build(ident):
            n=nodes[ident]
            if n['kind'] in ('row','column','button'):n['children']=[build(c) for c in children.get(ident,[])]
            return n
        out['groups'][gid]={'style':deepcopy(g['style']),'children':[build(c) for c in children['root']]}
    return out

def lower(value,groups,shallow):
    canonical,binding=lower_nested(expand(value,groups),groups,shallow)
    return canonical,{'transport':'flat-parent-v1','binding':binding,'content_dropped':False,'canonical_constraints_unchanged':True}

def flatten(value):
    """Lossless transport conversion for tests/replay, never repair invalid JSON."""
    out={'groups':{}}
    for gid,g in value['groups'].items():
        nodes=[]
        def visit(n,parent):
            row=deepcopy(n);kids=row.pop('children',[]);row['parent']=parent;nodes.append(row)
            for c in kids:visit(c,n['id'])
        for n in g['children']:visit(n,'root')
        out['groups'][gid]={'style':deepcopy(g['style']),'nodes':nodes}
    return out
