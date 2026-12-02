"""Measured overflow attribution, retaining node paths and wrapping evidence."""
from pathlib import Path
from .offline import read,save

def explain(folder,entry):
    folder=Path(folder);local=read(folder/'local.json');render=read(folder/'render/GeneratedScreen.json')
    diagnostics=render['diagnostics'];geo={x['id']:x for x in diagnostics['dslGeometry']}
    fragments={x['id']:x for x in diagnostics['dslTextFragments']}
    groups={g['id']:g for g in entry['preflight']['groups']};result=[]
    for i,item in enumerate(local['locals']):
        gid=item['group_id'];box=groups[gid]['box'];nodes=[]
        def visit(n,path):
            actual=geo.get(n['id']);text=fragments.get(n['id']);row={'id':n['id'],'path':path,'kind':n['kind'],'style':n.get('style',{})}
            if actual:
                b=actual['box'];row.update(box=b,overflow_px={'left':max(0,box[0]-b[0]),'top':max(0,box[1]-b[1]),'right':max(0,b[2]-box[2]),'bottom':max(0,b[3]-box[3])})
            if text:row.update(text=text['text'],rendered_fragments=text['lineBoxes'],fragment_count=len(text['lineBoxes']))
            nodes.append(row)
            for j,c in enumerate(n.get('children',[])):visit(c,path+f'/children/{j}')
        visit(item['root'],f'/locals/{i}/root')
        result.append({'group':gid,'ownership_box':box,'available_width':box[2]-box[0],'available_height':box[3]-box[1],'nodes':nodes})
    return {'groups':result,'note':'DOM node and Range fragment measurements; fragment count is not assumed to equal text line count. Bounds tolerance remains 1px.'}

def save_explanation(folder,entry):save(Path(folder)/'LAYOUT_DIAGNOSIS.json',explain(folder,entry))
