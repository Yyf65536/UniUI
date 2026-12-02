"""Opt-in live text-reference protection; no ownership reassignment or repair."""
import math
CONTRACT='source_live_delegate_ownership_v1'


def validate_config(config):
    flag=config.get('source_duplicate_dependency_contract')
    if flag not in (None,CONTRACT):raise ValueError('UNKNOWN_SOURCE_DELEGATE_DEPENDENCY_CONTRACT')
    if flag and (not config.get('accepted_grouping_dir') or any(config.get(k)!=v for k,v in {
        'source_pipeline_revision':'source_execution_v6','local_structure':'semantic_leaves_v1',
        'local_coordinate_contract':'declared_source_frame_v1','source_content_contract':'source_execution_v2'
    }.items())):raise ValueError('SOURCE_DELEGATE_DEPENDENCY_REQUIRES_BOUND_DECLARED_LEAVES')
    return flag


def referenced_targets(dsl):
    """Protect existing same-group references even if their schema later fails.

    Never create a missing target, guess a replacement or move text across groups.
    Final executable validation remains responsible for validity/containment.
    """
    refs={}
    for group in dsl['children']:
        for node in group['children']:
            target=node.get('properties',{}).get('textDelegate')
            if isinstance(target,str):refs.setdefault((group['id'],target),[]).append(node['id'])
    return refs


def fit_conflicts(dsl,group_id,target_id,box):
    """A proposed GROUP-frame text box must stay inside every live owner.

    Same unchanged 2px tolerance as executable validation. Invalid ownership is
    not repaired or exempted; abstaining preserves it for the final validator.
    Unreferenced leaves retain the existing fit policy.
    """
    group=next(g for g in dsl['children'] if g['id']==group_id)
    owners=[n for n in group['children'] if n.get('properties',{}).get('textDelegate')==target_id]
    conflicts=[]
    def valid(values):
        return (len(values)==4 and all(type(v) in (int,float) and math.isfinite(v) for v in values)
                and values[2]>0 and values[3]>0)
    for owner in owners:
        s=owner.get('style',{});offset=s.get('offset',[])
        bounds=[*offset,s.get('width'),s.get('height')] if isinstance(offset,list) else []
        reason=None
        if owner.get('type')!='button' or not valid(bounds):reason='invalid_live_delegate_owner'
        elif not valid(box):reason='invalid_proposed_text_box'
        else:
            x,y,w,h=box;ox,oy,ow,oh=bounds
            if x<ox-2 or y<oy-2 or x+w>ox+ow+2 or y+h>oy+oh+2:
                reason='proposed_text_outside_live_button'
        if reason:conflicts.append({'owner':owner['id'],'owner_box':bounds,'reason':reason})
    return conflicts
