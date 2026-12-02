"""Reallocate unused row width to repeated card containers, never their assets.

Applies only to an explicit space-between row of fixed-width card columns.
It does not reduce typography, change children, resize artwork, or clip text.
Strict rendering gates must still pass after applying this proposed repair.
"""
from copy import deepcopy

def allocate_tracks(root,measurements):
    root=deepcopy(root);changes=[]
    geo={n['id']:n['box'] for n in measurements}
    def visit(n,path):
        s=n.get('style',{});children=n.get('children',[])
        if n['kind']=='row' and s.get('justifyContent')=='space-between' and len(children)>=2:
            eligible=all(c['kind']=='column' and isinstance(c.get('style',{}).get('width'),(int,float))
                and not any(k in c.get('style',{}) for k in ('flex','minWidth','maxWidth','marginLeft','marginRight'))
                and any(x['kind']=='text' for x in c.get('children',[]))
                and any(x['kind']=='separator' for x in c.get('children',[])) for c in children)
            if eligible:
                b=geo[n['id']];border=s.get('borderWidth',0)
                inner=b[2]-b[0]-s.get('paddingLeft',s.get('padding',0))-s.get('paddingRight',s.get('padding',0))-2*border
                width=(inner-s.get('gap',0)*(len(children)-1))/len(children)
                # Expansion only: no asset/container compression hidden here.
                if width>max(c['style']['width'] for c in children):
                    for i,c in enumerate(children):
                        changes.append({'path':path+f'/children/{i}/style/width','node':c['id'],'before':c['style']['width'],'after':width})
                        c['style']['width']=width
        for i,c in enumerate(children):visit(c,path+f'/children/{i}')
    visit(root,'');return root,changes

def verify_only_widths(before,after,changes):
    restored=deepcopy(after)
    for c in changes:
        parts=c['path'].strip('/').split('/');x=restored
        for part in parts[:-1]:x=x[int(part)] if isinstance(x,list) else x[part]
        assert x[parts[-1]]==c['after'];x[parts[-1]]=c['before']
    assert restored==before,'NON_TRACK_CHANGE'
