"""Report parent/child cardinality in flat coordinates before nested validation.

No conversion, invented child, dropped spacer, or relaxed empty-container rule.
"""
from collections import Counter
from viewport_v3.errors import issue


def diagnose(value):
    errors=[]
    if not isinstance(value,dict) or not isinstance(value.get('groups'),dict):
        return errors
    for gid,group in value['groups'].items():
        if not isinstance(group,dict) or not isinstance(group.get('nodes'),list):
            continue
        nodes=[(i,n) for i,n in enumerate(group['nodes']) if isinstance(n,dict)]
        ids=Counter(n.get('id') for _,n in nodes if isinstance(n.get('id'),str))
        children=Counter(n.get('parent') for _,n in nodes if isinstance(n.get('parent'),str))
        for i,node in nodes:
            path=f'/groups/{gid}/nodes/{i}';ident=node.get('id');kind=node.get('kind')
            if isinstance(ident,str) and kind in ('row','column','button') and children[ident]==0:
                errors.append(issue('flat_tree','CONTAINER_CHILDREN',path,
                    'at least one real child whose parent is this ID; use a separator for a genuine blank footprint, not an empty container',
                    {'id':ident,'kind':kind,'role':node.get('role'),'child_count':0},group=gid,node=ident))
            if isinstance(ident,str) and ids.get(ident,0)>1:
                errors.append(issue('flat_tree','DUPLICATE_ID',path+'/id','unique ID',ident,group=gid))
            parent=node.get('parent')
            if isinstance(parent,str) and parent!='root' and parent not in ids:
                errors.append(issue('flat_tree','UNKNOWN_PARENT',path+'/parent','existing node ID or root',parent,group=gid))
    return errors
