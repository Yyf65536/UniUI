"""Explicit, lossless structural repair for detached children keyed by parent ID.

This is NOT permissive JSON/schema acceptance. Only an unambiguous forest can
be reconstructed; the result must still pass the existing closed map schema
and canonical validator. Original invalid output remains a recorded failure.
"""
from copy import deepcopy
from collections import Counter
import json

def repair_detached(value):
    if not isinstance(value,dict) or not isinstance(value.get('groups'),dict):raise ValueError('ENVELOPE')
    v=deepcopy(value);sidecars={};origins={}
    for k,item in v.items():
        if k=='groups':continue
        if isinstance(item,list):pairs={k:item};declared=None
        elif k.startswith('__children_') and k[len('__children_'):] in v['groups'] and isinstance(item,dict):
            pairs=item;declared=k[len('__children_'):]
        else:raise ValueError('UNKNOWN_SIDECAR_SHAPE:'+k)
        for parent,children in pairs.items():
            if parent in sidecars or not isinstance(children,list) or not children:raise ValueError('AMBIGUOUS_OR_EMPTY_CHILDREN:'+parent)
            sidecars[parent]=children;origins[parent]=(k,declared)
    if not sidecars:raise ValueError('NO_DETACHED_CHILDREN')
    # Each node payload, excluding children, must survive byte-for-byte in value.
    def payloads(x):
        result=Counter()
        if isinstance(x,dict):
            if 'id' in x and 'kind' in x:
                result[json.dumps({k:v for k,v in x.items() if k!='children'},sort_keys=True,ensure_ascii=False)]+=1
            for v in x.values():result.update(payloads(v))
        elif isinstance(x,list):
            for v in x:result.update(payloads(v))
        return result
    before=payloads(v);seen=set();consumed=set();bindings=[]
    def walk(node,gid):
        if not isinstance(node,dict) or not isinstance(node.get('id'),str):raise ValueError('INVALID_NODE')
        ident=node['id']
        if ident in seen:raise ValueError('DUPLICATE_OR_CYCLE:'+ident)
        seen.add(ident)
        if ident in sidecars:
            if 'children' in node or node.get('kind') not in ('row','column','button'):raise ValueError('CHILDREN_OVERWRITE_OR_LEAF:'+ident)
            origin,declared=origins[ident]
            if declared is not None and declared!=gid:raise ValueError('CROSS_GROUP:'+ident)
            if not ident.startswith(gid):raise ValueError('UNBOUND_PARENT_GROUP:'+ident)
            node['children']=sidecars[ident];consumed.add(ident)
            bindings.append({'parent_id':ident,'group':gid,'source_key':origin,'children_ids':[c.get('id') for c in node['children']]})
        for child in node.get('children',[]):walk(child,gid)
    for gid,g in v['groups'].items():
        for n in g.get('children',[]):walk(n,gid)
    if consumed!=set(sidecars):raise ValueError('UNCONSUMED_CHILDREN:'+str(sorted(set(sidecars)-consumed)))
    result={'groups':v['groups']}
    if before!=payloads(result):raise ValueError('NODE_PAYLOAD_LOSS')
    return result,{'bindings':bindings,'node_payload_count':sum(before.values()),'all_payloads_preserved':True,'all_sidecars_consumed_once':True}
