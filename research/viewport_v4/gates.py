from viewport_v3_live.geometry_gate_v2 import gate as original_gate
from viewport_v2.regions import area

def gate(unified,render):
    result=original_gate(unified,render,tolerance=1)
    fragments=render['diagnostics']['dslTextFragments'];geo=render['diagnostics']['dslGeometry']
    for l in unified.get('topology',{}).get('layers',[]):
        if l['relation']!='non_occluding':continue
        gid=l['node']['id'];targets=l['targets']
        a=[(f['id'],b) for f in fragments if f['id'].startswith(gid+'__') for b in f['lineBoxes']]
        b=[(f['id'],box) for f in fragments if any(f['id'].startswith(t+'__') for t in targets) for box in f['lineBoxes']]
        for x,xb in a:
            for y,yb in b:
                if area(xb,yb)>1:
                    result['issues'].append({'stage':'layer','code':'UNEXPECTED_INK_OCCLUSION','node':x,'other_node':y,'group':gid,'boxes':[xb,yb]})
        comp=next(c for c in unified['components'] if c['id']==gid)
        def walk(n):
            if 'backgroundColor' in n.get('style',{}):result['issues'].append({'stage':'layer','code':'NONOCCLUDING_LAYER_OPAQUE_FILL','node':n['id'],'group':gid})
            for c in n.get('children',[]):walk(c)
        walk(comp['root'])
    result['geometry_check_passed']=not result['issues']
    result['typed_layer_ink_check']=True
    return result
