"""Strict post-render gate; catches content escaping a falsely shortened root."""
from collections import Counter
import json
from .layout_diagnostics import analyze

def inventory(root):
    values=[]
    def visit(n):
        keys=('text','icon','placeholder','value','placeholderColor','action','disabled','checked','keyboardType','secureTextEntry')
        value={k:n[k] for k in keys if k in n}
        if value:values.append(json.dumps({'kind':n['kind'],**value},sort_keys=True,ensure_ascii=False))
        for child in n.get('children',[]):visit(child)
    visit(root);return Counter(values)

def gate(unified,render,tolerance=1):
    result=analyze(unified,render,tolerance)
    geometry={n['id']:n for n in render['diagnostics']['dslGeometry']}
    for i,c in enumerate(unified['components']):
        expected=c['box']
        def visit(n,path):
            found=geometry.get(n['id'])
            if found:
                box=found['box']
                if (box[0]<expected[0]-tolerance or box[1]<expected[1]-tolerance or
                    box[2]>expected[2]+tolerance or box[3]>expected[3]+tolerance):
                    result['issues'].append({'stage':'layout','code':'NODE_OUTSIDE_OWNERSHIP','path':path,
                        'group':c['id'],'node':n['id'],'expected_region':expected,'actual_box':box})
            for j,child in enumerate(n.get('children',[])):visit(child,path+f'/children/{j}')
        visit(c['root'],f'/components/{i}/root')
    result['geometry_check_passed']=not result['issues']
    return result
