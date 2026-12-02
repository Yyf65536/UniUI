"""Spacing feedback changes only the axes with measured ownership overflow."""
from copy import deepcopy

def axes(issues):
    result={}
    for error in issues:
        gid=error.get('group');actual=error.get('actual_box',error.get('actual_line_box'));expected=error.get('expected_region')
        if not gid or not actual or not expected:continue
        for axis,name in [(0,'horizontal'),(1,'vertical')]:
            if actual[axis]<expected[axis]-1 or actual[axis+2]>expected[axis+2]+1:result.setdefault(gid,set()).add(name)
    return result

def adjust(root,factor,directions):
    assert factor in (.75,.5,.25,0)
    out=deepcopy(root);changes=[]
    keys=set()
    if 'horizontal' in directions:keys.update(['paddingLeft','paddingRight','marginLeft','marginRight'])
    if 'vertical' in directions:keys.update(['paddingTop','paddingBottom','marginTop','marginBottom'])
    def walk(n):
        s=n.get('style',{});selected=set(keys)
        axis=n.get('layout') if n['kind']=='button' else n['kind']
        if axis=='row' and 'horizontal' in directions or axis=='column' and 'vertical' in directions:selected.add('gap')
        for key in selected:
            value=s.get(key)
            if type(value) in (int,float) and value>0:
                s[key]=value*factor;changes.append({'node':n['id'],'field':key,'before':value,'after':s[key]})
        for c in n.get('children',[]):walk(c)
    walk(out);return out,changes
