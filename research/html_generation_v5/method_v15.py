"""Recursive wire tree, losslessly projected to the unchanged Mobile hierarchy."""
from copy import deepcopy
import hashlib
import json
from viewport_v3.contracts import schema_errors
from viewport_v3.errors import parse_json
from .method_v11 import build as previous_build,enable_typography
from .method_v9 import strict_decode
from .method_v6 import concise_errors


TREE_GUIDE='''OUTPUT: exactly one object with style and children. The host supplies the root's group identity, outer dimensions and row/column direction from the shallow plan. style contains only this implicit root's inside-frame style; no root width, height or margins.
children is a nested semantic tree in visual child order. Each node has id, kind, role, style and the kind-specific fields in the schema. Put descendants directly in the children array of their actual row/column/button parent. Do not emit parent fields, a flat nodes list, group wrappers or a node named root. All node IDs are unique inside this group. Row, column and button nodes require nonempty children; leaves may omit children or use an empty array. Keep complete paragraphs in text nodes, and preserve meaningful card/row/section containers.
The same typed Mobile component vocabulary is used: text, row, column, button, input, icon, checkbox, separator. Text/input require fontSize, lineHeight and color. fontWeight is a quoted string. fontFamily is system, sans-serif, serif or monospace. Text and input support fontStyle normal/italic and nonnegative letterSpacing. No arbitrary HTML/CSS fields or descriptive plan metadata. Only width/minWidth/maxWidth may be percentages; height is numeric pixels. For an empty visible artwork footprint use a separator. A button must have a child, which may be a transparent separator when the source button is visually blank.
'''


def recursive_schema(flat):
    s=deepcopy(flat)
    s['properties']['children']=dict(type='array',minItems=1,maxItems=249,items={'$ref':'#/$defs/node'})
    del s['properties']['nodes'];s['required']=['style','children']
    for v in s['$defs']['node']['anyOf']:
        v['properties'].pop('parent');v['required'].remove('parent')
        kind=v['properties']['kind']['enum'][0]
        children=dict(type='array',items={'$ref':'#/$defs/node'})
        if kind in ('row','column','button'):
            children['minItems']=1;v['required'].append('children')
        else:children['maxItems']=0
        v['properties']['children']=children
    return s


def flat_schema(recursive):
    s=deepcopy(recursive)
    s['properties']['nodes']=dict(type='array',items={'$ref':'#/$defs/node'},minItems=1,maxItems=249)
    del s['properties']['children'];s['required']=['style','nodes']
    for v in s['$defs']['node']['anyOf']:
        v['properties'].pop('children');v['required']=[k for k in v['required'] if k!='children']
        v['properties']['parent']=dict(type='string',pattern='^[A-Za-z][A-Za-z0-9_-]{0,50}$')
        v['required'].append('parent')
    return s


def flatten(value):
    rows=[];seen=set();empty=[]
    def walk(node,parent,depth):
        if depth>10:raise ValueError('NODE_DEPTH exceeds10')
        ident=node['id']
        if ident in seen or ident=='root':raise ValueError('DUPLICATE_OR_RESERVED_NODE_ID:'+ident)
        seen.add(ident)
        if len(seen)>249:raise ValueError('NODE_COUNT includes implicit root; maximum250')
        row={k:deepcopy(v) for k,v in node.items() if k!='children'};row['parent']=parent;rows.append(row)
        if node.get('children')==[]:empty.append(ident)
        for child in node.get('children',[]):walk(child,ident,depth+1)
    for child in value['children']:walk(child,'root',1)
    flat=dict(style=deepcopy(value['style']),nodes=rows)
    # Rebuild and compare all semantic content, styles, actions and child order.
    indexed={r['id']:{k:deepcopy(v) for k,v in r.items() if k!='parent'} for r in rows}
    restored=dict(style=deepcopy(value['style']),children=[])
    for row in rows:
        parent=restored if row['parent']=='root' else indexed[row['parent']]
        parent.setdefault('children',[]).append(indexed[row['id']])
    normalized=deepcopy(value)
    def clean(node):
        for child in node.get('children',[]):clean(child)
        if node.get('children')==[]:node.pop('children')
    clean(normalized)
    assert restored==normalized,'TREE_ROUNDTRIP_MISMATCH'
    return flat,empty


def validate_recursive(value,schema):
    # Each branch has a disjoint constant kind. Dispatch once per node rather
    # than recursively exploring every anyOf branch at every tree depth.
    root=deepcopy(schema);root['properties']['children']['items']={}
    errors=schema_errors(value,root,'recursive_wire_v15')
    if errors:return errors
    variants={v['properties']['kind']['enum'][0]:v for v in schema['$defs']['node']['anyOf']}
    def walk(node,path,depth):
        if depth>10:return [dict(stage='recursive_wire_v15',code='NODE_DEPTH',path=path)]
        if not isinstance(node,dict) or node.get('kind') not in variants:
            return [dict(stage='recursive_wire_v15',code='NODE_KIND',path=path)]
        branch=deepcopy(variants[node['kind']]);branch['properties']['children']['items']={}
        branch['$defs']=schema['$defs']
        issues=schema_errors(node,branch,'recursive_wire_v15')
        for issue in issues:issue['path']=path+issue.get('path','')
        if issues:return issues
        return [e for index,child in enumerate(node.get('children',[])) for e in walk(child,path+'/children/'+str(index),depth+1)]
    return [e for index,node in enumerate(value['children']) for e in walk(node,'/children/'+str(index),1)]


def build(model,case,group,arm,repair=None,preview=None):
    body,bindings,shallow=previous_build(model,case,group,arm,repair,preview)
    if arm=='dsl':
        first=body['input'][0]['content'][0];head,evidence=first['text'].split('SHARED_SOURCE_EVIDENCE=',1)
        start=head.index('OUTPUT: exactly one object with style and nodes;')
        end=head.index('FONT TABLE:',start)
        head=head[:start]+TREE_GUIDE+'\n'+head[end:]
        head=head.replace('every parent against the node list','every nested parent/child relationship').replace("Return the complete group without an explanatory plan.","Return the complete nested group without an explanatory plan.")
        first['text']=head+'SHARED_SOURCE_EVIDENCE='+evidence
        body['text']['format']['schema']=recursive_schema(body['text']['format']['schema'])
        body['text']['format']['name']='recursive_source_owned_group'
    return body,bindings,shallow


def decode(text,body,case,group,shallow,arm):
    if arm!='dsl':
        from .method_v11 import decode as previous_decode
        return previous_decode(text,body,case,group,shallow,arm)
    value,errors=parse_json(text,'recursive_wire_v15')
    if not errors:errors=validate_recursive(value,body['text']['format']['schema'])
    if errors:return None,dict(valid=False,issues=concise_errors(errors,body['text']['format']['schema']))
    try:flat,empty=flatten(value)
    except (ValueError,AssertionError) as error:
        return None,dict(valid=False,issues=[dict(stage='recursive_wire_v15',code='TREE_STRUCTURE',message=str(error))])
    canonical_body=deepcopy(body);canonical_body['text']['format']['schema']=flat_schema(body['text']['format']['schema'])
    canonical,report=strict_decode(json.dumps(flat,ensure_ascii=False),canonical_body,case,group,shallow,arm)
    report.update(wire_format='recursive_tree_v15',lossless_tree_projection_verified=True,
        empty_leaf_markers_removed=empty,semantic_payload_rewritten=False,
        original_response_sha256=hashlib.sha256(text.encode()).hexdigest(),
        projection='Preorder tree to parent links preserves every style, text, action and sibling order. The unchanged canonical validator and HTML compiler still gate acceptance. Empty leaf children markers have no semantic content.')
    return canonical,report
