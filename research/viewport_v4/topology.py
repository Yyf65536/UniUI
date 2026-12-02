"""Source-only guillotine flow topology plus explicit reviewed overlay layers.

Unknown two-dimensional overlap is an error. No model may alter this tree.
Native core evidence remains separately bound from ownership/context regions.
"""
from copy import deepcopy
import math
from viewport_v2.dsl import digest

def bounds(groups):
    return [min(g['core_box'][0] for g in groups),min(g['core_box'][1] for g in groups),
            max(g['core_box'][2] for g in groups),max(g['core_box'][3] for g in groups)]
def components(groups,axis):
    parts=[];end=None
    for g in sorted(groups,key=lambda g:g['core_box'][axis]):
        a,b=g['core_box'][axis],g['core_box'][axis+2]
        if end is None or a>=end:
            parts.append([g]);end=b
        else:parts[-1].append(g);end=max(end,b)
    return parts

def flow(groups):
    if len(groups)==1:return {'kind':'group','id':groups[0]['id'],'core_box':groups[0]['core_box']}
    for axis,kind in [(1,'column'),(0,'row')]:
        parts=components(groups,axis)
        if len(parts)>1:return {'kind':kind,'core_box':bounds(groups),'children':[flow(p) for p in parts]}
    raise ValueError('UNDECLARED_2D_OVERLAP:'+','.join(g['id'] for g in groups))

def assign(tree,parent,groups,pad=24):
    tree['box']=list(parent)
    if tree['kind']=='group':
        g=groups[tree['id']];g['box']=list(parent)
        return
    axis=0 if tree['kind']=='row' else 1
    children=tree['children']
    for i,c in enumerate(children):
        core=c['core_box'];b=list(parent)
        lo=(children[i-1]['core_box'][axis+2]+core[axis])/2 if i else parent[axis]
        hi=(core[axis+2]+children[i+1]['core_box'][axis])/2 if i+1<len(children) else parent[axis+2]
        if axis==1:lo=max(lo,core[axis]-pad);hi=min(hi,core[axis+2]+pad)
        b[axis]=lo;b[axis+2]=hi
        assign(c,b,groups,pad)

def validate(topology,groups,canvas):
    table={g['id']:g for g in groups};seen=[];w,h=canvas
    assert len(table)==len(groups),'DUPLICATE_SOURCE_GROUP'
    def check(node,parent=None):
        b=node['box'];assert len(b)==4 and all(type(x) in (int,float) and math.isfinite(x) for x in b)
        assert 0<=b[0]<b[2]<=w and 0<=b[1]<b[3]<=h,'SOURCE_BOUNDS'
        if parent:assert b[0]>=parent[0] and b[1]>=parent[1] and b[2]<=parent[2] and b[3]<=parent[3],'TREE_PARENT_BOUNDS'
        if node['kind']=='group':
            gid=node['id'];assert gid in table and gid not in seen,'TREE_GROUP_ID'
            assert table[gid]['box']==b,'TREE_GEOMETRY_MISMATCH';seen.append(gid)
            c=table[gid]['core_box'];assert c[0]>=b[0]-1e-5 and c[1]>=b[1]-1e-5 and c[2]<=b[2]+1e-5 and c[3]<=b[3]+1e-5,'CORE_NOT_CONTAINED'
        else:
            assert node['kind'] in ('row','column') and len(node['children'])>1
            axis=0 if node['kind']=='row' else 1;end=b[axis]
            for c in node['children']:
                assert c['box'][axis]>=end-1e-8,'FLOW_SIBLING_OVERLAP';end=c['box'][axis+2];check(c,b)
    check(topology['flow'])
    for layer in topology['layers']:
        assert layer['relation'] in ('occluding','non_occluding') and layer['source_review_sha256'],'UNREVIEWED_OVERLAY'
        assert layer['targets'] and all(x in table and x!=layer['node']['id'] for x in layer['targets'])
        check(layer['node'])
    assert set(seen)==set(table) and len(seen)==len(table),'TREE_COVERAGE'
    # Every overlap between group ownership regions must have an exact declared relation.
    declared={frozenset((l['node']['id'],target)) for l in topology['layers'] for target in l['targets']}
    for i,a in enumerate(groups):
        for b in groups[i+1:]:
            x,y=a['box'],b['box']
            overlap=min(x[2],y[2])-max(x[0],y[0])>1e-7 and min(x[3],y[3])-max(x[1],y[1])>1e-7
            if overlap:assert frozenset((a['id'],b['id'])) in declared,'UNDECLARED_OWNERSHIP_OVERLAP:'+a['id']+':'+b['id']
    return True

def adapt(pre,review):
    gs=deepcopy(pre['groups']);canvas=pre['canvas'];sx=canvas[0]/pre['native_size'][0];sy=canvas[1]/pre['native_size'][1]
    for g in gs:
        g['core_box']=g.get('core_box',g['box']);g['native_core_box']=g.get('native_core_box',g['native_box'])
    table={g['id']:g for g in gs}
    for change in review.get('core_corrections',[]):
        g=table[change['id']];assert g['native_core_box']==change['old_native_core'],'SOURCE_REVIEW_STALE'
        g['native_core_box']=change['new_native_core'];a,b,c,d=g['native_core_box'];g['core_box']=[a*sx,b*sy,c*sx,d*sy]
    layers=review.get('layers',[]);layerids={l['id'] for l in layers}
    tree=flow([g for g in gs if g['id'] not in layerids]);assign(tree,[0,0,*canvas],table)
    layernodes=[]
    for l in layers:
        g=table[l['id']];g['box']=list(g['core_box'])
        layernodes.append({'node':{'kind':'group','id':g['id'],'core_box':g['core_box'],'box':g['box']},
                           'relation':l['relation'],'targets':l['targets'],'source_review_sha256':digest(review)})
    for g in gs:
        g['native_box']=[g['box'][0]/sx,g['box'][1]/sy,g['box'][2]/sx,g['box'][3]/sy]
        g['region_rule']='v4 recursive flow ownership with24px vertical context; explicit reviewed layer uses source core'
    topology={'flow':tree,'layers':layernodes,'review_sha256':digest(review)}
    validate(topology,gs,canvas)
    return {'valid':True,'groups':gs,'canvas':canvas,'topology':topology,'original_preflight_valid':pre['valid']}
