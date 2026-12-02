"""Frozen-threshold landmark measurements from explicit semantic review bindings.

Never matches by geometric closeness. Missing/ambiguous targets remain in the
five-landmark denominator; no ownership wrapper can stand in for real content.
"""
import math
from pathlib import Path
from .common import read,save,sha,N

def union(boxes):return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]

def evaluate(folder,page,review):
    folder=Path(folder);landmarks=read(N/'LANDMARKS.v2.json')['pages'][page]
    u=read(folder/'unified-dsl.json');render=read(folder/'render/GeneratedScreen.json')
    nodes={}
    def visit(n):
        assert n['id'] not in nodes;nodes[n['id']]=n
        for c in n.get('children',[]):visit(c)
    for c in u['components']:visit(c['root'])
    geometry={n['id']:n['box'] for n in render['diagnostics']['dslGeometry']}
    fragments={n['id']:n for n in render['diagnostics']['dslTextFragments']}
    bindings={r['id']:r for r in review['landmarks']};assert set(bindings)=={x['id'] for x in landmarks}
    rows=[]
    for l in landmarks:
        b=bindings[l['id']];row={'id':l['id'],'description':l['description'],'source_box':l['source_box'],'status':b['status'],'reason':b['reason'],'position_pass':False}
        if b['status']=='matched':
            ids=b['nodes'];assert ids and all(i in nodes for i in ids),'REAL_DSL_NODES_ONLY'
            if l['target_kind'] in ('button','input'):assert any(nodes[i]['kind']==l['target_kind'] for i in ids),'FUNCTIONAL_NODE_REQUIRED'
            if b['measure']=='text':
                boxes=[box for i in ids for box in fragments[i]['lineBoxes']]
                assert boxes
            else:
                assert b['measure']=='node';boxes=[geometry[i] for i in ids]
            actual=union(boxes);expected=l['source_box'];dx=(actual[0]+actual[2]-expected[0]-expected[2])/2;dy=(actual[1]+actual[3]-expected[1]-expected[3])/2
            center=math.hypot(dx,dy);edge=max(abs(a-s) for a,s in zip(actual,expected));wrong_group=any(not i.startswith(l['group']+'__') for i in ids)
            row.update(nodes=ids,measure=b['measure'],actual_box=actual,center_distance_px=center,max_edge_error_px=edge,wrong_source_group=wrong_group,
                position_pass=center<=8 and edge<=12 and not wrong_group)
        else:
            assert b['status'] in ('missing','ambiguous');row.update(actual_box=None,center_distance_px=None,max_edge_error_px=None)
        rows.append(row)
    major=[d for d in review['visual_defects'] if d['severity']=='major']
    passed=sum(r['position_pass'] for r in rows);matched=sum(r['status']=='matched' for r in rows)
    result={'page':page,'folder':str(folder),'landmarks':rows,'position_pass_count':passed,'position_denominator':5,'semantic_targets_present':matched,
        'layout_usable':matched==5 and passed>=4 and not major,'visual_defects':review['visual_defects'],'visual_summary':review['visual_summary'],
        'review_type':'assistant source/render visual comparison, not independent human acceptance','render_sha256':sha(folder/'render/GeneratedScreen.png'),
        'review_bindings':review,'geometry_passed':read(folder/'STRONG_GATE.json')['geometry_check_passed']}
    return result

def inventory(folder):
    folder=Path(folder);u=read(folder/'unified-dsl.json');d=read(folder/'render/GeneratedScreen.json')['diagnostics'];geo={n['id']:n['box'] for n in d['dslGeometry']};rows=[]
    def walk(n,group):
        text=' '.join(str(n.get(k,'')) for k in ('text','placeholder','value')).strip()
        rows.append({'group':group,'id':n['id'],'kind':n['kind'],'role':n['role'],'text':text,'box':geo.get(n['id']),'children':[x['id'] for x in n.get('children',[])]})
        for c in n.get('children',[]):walk(c,group)
    for c in u['components']:walk(c['root'],c['id'])
    return rows
