"""Minimum text-driven width expansion for centered repeated flex buttons/cards.

Use measured text-range widths, not font shrinking or all unused row width.
Real column-layout buttons remain buttons with their exact actions/children.
"""
from copy import deepcopy
import math

def allocate(root,diagnostics):
    out=deepcopy(root);changes=[];geo={n['id']:n['box'] for n in diagnostics['dslGeometry']}
    fragments={}
    for f in diagnostics['dslTextFragments']:fragments.setdefault(f['id'],[]).extend(f['lineBoxes'])
    def axis(n):return n.get('layout') if n['kind']=='button' else n['kind']
    def walk(n):
        style=n.get('style',{});kids=n.get('children',[])
        if axis(n)=='row' and style.get('justifyContent')=='space-between' and len(kids)>=2 and n['id'] in geo:
            eligible=all(axis(c)=='column' and c.get('style',{}).get('alignItems')=='center'
                and type(c.get('style',{}).get('width')) in (int,float)
                and not any(k in c['style'] for k in ('flex','minWidth','maxWidth','marginLeft','marginRight'))
                and any(x['kind']=='text' and x['id'] in fragments for x in c.get('children',[])) for c in kids)
            if eligible and max(c['style']['width'] for c in kids)-min(c['style']['width'] for c in kids)<1e-6:
                before=kids[0]['style']['width'];need=before
                for c in kids:
                    s=c['style'];padding=s.get('paddingLeft',0)+s.get('paddingRight',0)+2*s.get('borderWidth',0)
                    for text in c['children']:
                        if text['kind']!='text' or text['id'] not in fragments:continue
                        boxes=fragments[text['id']]
                        if len(boxes)<2:continue
                        t=text['style'];required=sum(b[2]-b[0] for b in boxes)+t.get('marginLeft',0)+t.get('marginRight',0)+padding
                        need=max(need,math.ceil(required*4)/4+1)
                b=geo[n['id']];inner=b[2]-b[0]-style.get('paddingLeft',0)-style.get('paddingRight',0)-2*style.get('borderWidth',0)
                if need>before and need*len(kids)+style.get('gap',0)*(len(kids)-1)<=inner:
                    for c in kids:
                        changes.append({'node':c['id'],'field':'width','before':before,'after':need,'reason':'measured wrapped label requires more width; expansion limited to minimum quarter-pixel demand plus1px rounding margin'})
                        c['style']['width']=need
        for c in kids:walk(c)
    walk(out)
    restored=deepcopy(out)
    def undo(n):
        for c in changes:
            if c['node']==n['id']:n['style'][c['field']]=c['before']
        for child in n.get('children',[]):undo(child)
    undo(restored);assert restored==root
    return out,changes
