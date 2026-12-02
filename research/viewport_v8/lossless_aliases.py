"""Explicit lossless input-dialect normalization; raw schema failures retained.

Only redundant direction equal to the actual host/node direction and misplaced
input placeholderColor are translated. This cannot rescue conflicts, change a
layout, drop content, coerce types, or weaken the canonical validator.
"""
from copy import deepcopy
from viewport_v3.errors import ContractError,issue
from .flat_wire import lower as strict_lower

def normalize(value,shallow):
    out=deepcopy(value);receipt=[];plan={g['id']:g['layout'] for g in shallow['groups']}
    if not isinstance(out,dict) or not isinstance(out.get('groups'),dict):return out,receipt
    def style(owner,direction,path,is_input=False):
        s=owner.get('style')
        if not isinstance(s,dict):return
        if 'flexDirection' in s:
            actual=s['flexDirection']
            if direction not in ('row','column') or actual!=direction:
                raise ContractError([issue('dialect','DIRECTION_CONFLICT',path+'/style/flexDirection',direction,actual)])
            receipt.append({'operation':'redundant_direction','path':path+'/style/flexDirection','value':actual,'preserved_by':'host shallow.layout or explicit node kind/button.layout'})
            del s['flexDirection']
        if is_input and 'placeholderColor' in s:
            color=s['placeholderColor'];existing=owner.get('placeholderColor')
            if existing is not None and existing!=color:
                raise ContractError([issue('dialect','PLACEHOLDER_COLOR_CONFLICT',path+'/placeholderColor',existing,color)])
            receipt.append({'operation':'relocate_placeholder_color','path':path,'value':color,'previous_top_present':'placeholderColor' in owner,'previous_top':existing})
            owner['placeholderColor']=s.pop('placeholderColor')
    for gid,group in out['groups'].items():
        if not isinstance(group,dict):continue
        style(group,plan.get(gid),'/groups/'+gid)
        if isinstance(group.get('nodes'),list):
            for i,node in enumerate(group['nodes']):
                if not isinstance(node,dict):continue
                direction=node.get('layout') if node.get('kind')=='button' else node.get('kind')
                style(node,direction,f'/groups/{gid}/nodes/{i}',node.get('kind')=='input')
    return out,receipt

def lower(value,groups,shallow):
    fixed,changes=normalize(value,shallow)
    canonical,binding=strict_lower(fixed,groups,shallow)
    return canonical,{'normalizations':changes,'raw_wire_schema_valid':not changes,'binding':binding,
        'canonical_constraints_unchanged':True,'text_fonts_actions_hierarchy_not_changed':True,
        'interpretation':'pipeline acceptance after explicit equivalent-dialect normalization; never raw wire compliance'}
