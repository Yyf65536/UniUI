"""Versioned field-level explanations; exact owned-root acceptance unchanged."""
from copy import deepcopy
from viewport_v3.contracts import schema_errors
from viewport_v3.errors import issue
from .owned_root_wire import schema, validate as previous


def explain(value, groups, entry):
    full=schema(groups,entry);envelope=deepcopy(full)
    for shape in envelope['properties']['groups']['properties'].values():
        shape['properties']['nodes']['items']={}
    errors=schema_errors(value,envelope,'owned_root_wire')
    if not isinstance(value,dict) or not isinstance(value.get('groups'),dict):return errors
    for gid,group in value['groups'].items():
        if gid not in full['properties']['groups']['properties'] or not isinstance(group,dict):continue
        nodes=group.get('nodes')
        if not isinstance(nodes,list):continue
        item=full['properties']['groups']['properties'][gid]['properties']['nodes']['items']
        variants=full['$defs'][item['$ref'].split('/')[-1]]['anyOf']
        variants={v['properties']['kind']['enum'][0]:v for v in variants}
        for index,node in enumerate(nodes):
            path=f'/groups/{gid}/nodes/{index}'
            kind=node.get('kind') if isinstance(node,dict) else None
            if not isinstance(kind,str) or kind not in variants:
                errors.append(issue('owned_root_wire','NODE_KIND',path+'/kind',sorted(variants),kind));continue
            selected=deepcopy(variants[kind]);selected['$defs']=full['$defs']
            for error in schema_errors(node,selected,'owned_root_wire'):
                error['path']=path+error['path'];errors.append(error)
    assert bool(errors)==bool(schema_errors(value,full,'owned_root_wire')),'DIAGNOSTIC_SCHEMA_PARITY'
    return errors


def validate(value,groups,shallow,entry):
    result=previous(value,groups,shallow,entry)
    if result.get('root_binding') is None:
        result['original_schema_issues']=result['issues']
        result['issues']=explain(value,groups,entry)
        result['diagnostic_version']='owned_root_diagnostics_v2'
    return result
