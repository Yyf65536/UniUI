"""Rebind explicit host-filling roots and a sole full-area input to new sources.

This is a source-adapter migration, not a model-content or visual-score repair.
No text, font, action, asset footprint, arbitrary child or hierarchy is changed.
"""
from copy import deepcopy

def rebind(local,old_pre,new_pre):
    out=deepcopy(local);old={g['id']:g for g in old_pre['groups']};new={g['id']:g for g in new_pre['groups']};changes=[]
    assert set(old)==set(new)
    for group in out['locals']:
        gid=group['group_id'];root=group['root'];a=old[gid]['box'];b=new[gid]['box']
        for axis,field in [(0,'width'),(1,'height')]:
            before=a[axis+2]-a[axis];after=b[axis+2]-b[axis]
            if abs(before-after)<.01:continue
            style=root.get('style',{});value=style.get(field)
            if type(value) not in (int,float) or abs(value-before)>1e-3:continue
            nodes=[root]
            children=root.get('children',[])
            if len(children)==1 and children[0]['kind']=='input':
                child=children[0];size=child.get('style',{}).get(field)
                if type(size) in (int,float) and abs(size-before)<=1e-3:nodes.append(child)
            for node in nodes:
                changes.append({'group':gid,'node':node['id'],'field':field,'before':node['style'][field],'after':after,
                    'reason':'explicit source-host filling dimension rebound to new reviewed ownership'})
                node['style'][field]=after
    restored=deepcopy(out)
    def visit(n):
        for delta in changes:
            if delta['node']==n['id']:n['style'][delta['field']]=delta['before']
        for c in n.get('children',[]):visit(c)
    for g in restored['locals']:visit(g['root'])
    assert restored==local
    return out,{'changes':changes,'all_other_payload_styles_and_hierarchy_preserved':True,'is_new_source_interpretation':True}
