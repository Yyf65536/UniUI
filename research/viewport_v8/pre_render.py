"""Move provable source-envelope errors before compilation, not past its gate.

Only explicit root dimensions and existing non-occluding layer fill rules are
checked. This never predicts glyph width or substitutes for measured geometry.
"""
from viewport_v3.errors import issue

def check(local,entry):
    pre=entry['preflight'];groups={g['id']:g for g in pre['groups']}
    transparent={l['node']['id'] for l in pre['topology']['layers'] if l['relation']=='non_occluding'}
    issues=[]
    for index,item in enumerate(local['locals']):
        gid=item['group_id'];root=item['root'];box=groups[gid]['box'];style=root.get('style',{})
        for axis,size,before,after in [(0,'width','marginLeft','marginRight'),(1,'height','marginTop','marginBottom')]:
            value=style.get(size);limit=box[axis+2]-box[axis]
            if type(value) in (int,float):
                extent=value+style.get(before,0)+style.get(after,0)
                if extent>limit+1:
                    issues.append(issue('source_layout','ROOT_EXPLICIT_EXTENT_EXCEEDS_OWNERSHIP',
                        f'/locals/{index}/root/style/{size}',{'maximum_extent':limit,'tolerance':1},
                        {'size':value,'margins':[style.get(before,0),style.get(after,0)],'extent':extent},
                        group=gid,node=root['id'],repair='Preserve source text, controls, typography and assets; correct container allocation or arrangement. Do not shrink fonts, clip or delete content.'))
        def walk(node,path):
            if gid in transparent and 'backgroundColor' in node.get('style',{}):
                issues.append(issue('layer','NONOCCLUDING_LAYER_OPAQUE_FILL',path+'/style/backgroundColor',
                    'existing source non-occluding layer has no opaque fills',node['style']['backgroundColor'],group=gid,node=node['id']))
            for i,child in enumerate(node.get('children',[])):walk(child,path+f'/children/{i}')
        walk(root,f'/locals/{index}/root')
    return {'valid':not issues,'issues':issues,'value':local if not issues else None,'render_gate_still_required':True}
