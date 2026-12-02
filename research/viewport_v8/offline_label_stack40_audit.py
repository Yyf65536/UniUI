"""Independent immutable payload, scope, undo and measured-layout audit."""
from pathlib import Path
from collections import Counter
from copy import deepcopy
import json
from viewport_v4.common import ROOT,read,sha,now

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
PROBE=OUT/'openai-unified-probe37'
D=OUT/'offline-label-stack40'


def indexed(local):
    nodes={}
    def walk(n,parent):
        assert n['id'] not in nodes
        nodes[n['id']]=(n,parent)
        for c in n.get('children',[]):walk(c,n['id'])
    for g in local['locals']:walk(g['root'],g['group_id'])
    return nodes


def run():
    result=read(D/'RESULTS.json');p=read(D/'PROTOCOL.json');assert all(sha(f)==h for f,h in p['inputs'].items())
    oldp=read(OLD/'PROTOCOL.json')
    expected={(m,page,arm) for m in oldp['models'] for page in oldp['pages'] for arm in ('raw','full')}
    expected|={('gpt-5.6-terra',page,'probe37_initial') for page in ['373','21']}
    assert len(result['rows'])==82 and {(r['model'],r['page'],r['arm']) for r in result['rows']}==expected
    assert Counter(r['status'] for r in result['rows'])=={'unchanged':75,'unavailable':4,'changed_rendered':3}
    checks=[]
    for r in result['rows']:
        if r['status']=='unavailable':assert r['candidate'] is None;continue
        proof=read(r['proof']);a=read(Path(r['baseline'])/'local.json');b=read(Path(r['candidate'])/'local.json')
        na,nb=indexed(a),indexed(b);assert na.keys()==nb.keys()
        for ident in na:
            x,parent=na[ident];y,other=nb[ident];assert parent==other
            if not x.get('children'):assert x==y
            else:
                assert {k:v for k,v in x.items() if k not in ('style','children')}=={k:v for k,v in y.items() if k not in ('style','children')}
                assert [c['id'] for c in x['children']]==[c['id'] for c in y['children']]
        restored=deepcopy(b);nr=indexed(restored)
        for change in reversed(proof['changes']):
            assert nr[change['node']][0]['style'][change['field']]==change['after']
            style=nr[change['node']][0]['style']
            if change['before_present']:style[change['field']]=change['before']
            else:style.pop(change['field'])
        assert restored==a
        if r['status']=='unchanged':assert not proof['changes'] and r['candidate']==r['baseline'];continue
        f=Path(r['candidate']);before=read(Path(r['baseline'])/'render/GeneratedScreen.json');after=read(f/'render/GeneratedScreen.json')
        assert after['typechecked'] and not after['pageErrors']
        bg={x['id']:x for x in before['diagnostics']['dslGeometry']};ag={x['id']:x for x in after['diagnostics']['dslGeometry']}
        bf={x['id']:x for x in before['diagnostics']['dslTextFragments']};af={x['id']:x for x in after['diagnostics']['dslTextFragments']}
        affected={s['group'] for s in proof['solutions']}
        assert set(bg)==set(ag) and set(bf)==set(af)
        assert all(bg[k]==ag[k] for k in bg if k.split('__')[0] not in affected)
        assert all(bf[k]==af[k] for k in bf if k.split('__')[0] not in affected)
        labels=[]
        for solution in proof['solutions']:
            for track in solution['tracks']:
                for measure in track['labels']:
                    ident=measure['label'];boxes=af[ident]['lineBoxes']
                    source=measure['source'];actual=[min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]
                    center=((actual[0]+actual[2]-source[0]-source[2])**2+(actual[1]+actual[3]-source[1]-source[3])**2)**.5/2
                    edge=max(abs(x-y) for x,y in zip(actual,source))
                    labels.append({'node':ident,'old_lines':len(bf[ident]['lineBoxes']),'new_lines':len(boxes),
                        'source_center_error':center,'source_edge_error':edge,'source_xy_pass':center<=8 and edge<=12})
        issues=read(f/'STRONG_GATE.json')['issues']
        affected_issues=[i for i in issues if i.get('group') in affected or i.get('node','').split('__')[0] in affected]
        checks.append({'model':r['model'],'page':r['page'],'arm':r['arm'],'affected_groups':sorted(affected),'labels':labels,
                       'other_groups_capture_exact':True,'affected_group_remaining_issues':len(affected_issues),'geometry_issues':[r['old_strong_issues'],r['new_strong_issues']],
                       'whole_page_geometry_pass':r['measurement']['geometry_pass'],'whole_page_anchor_pass':r['measurement']['anchor_gate_pass']})
    metrics=read(D/'metrics/RESULTS.json');assert len(metrics['rows'])==6
    mp=read(D/'metrics/PROTOCOL.json');assert all(sha(f)==h for f,h in mp['inputs'].items())
    for row in metrics['rows']:assert len(row['metrics'])==14 and row['measurement_status']=='evaluated'
    metric_delta=[{'model':a['model'],'page':a['page'],'source_arm':a['arm'].split('/')[0],'candidate_minus_baseline':{k:b['metrics'][k]-v for k,v in a['metrics'].items()}} for a,b in zip(metrics['rows'][::2],metrics['rows'][1::2])]
    hash_counts={}
    for m in [OLD/'FREEZE.json',PROBE/'FREEZE.json',ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        h=read(m);h=h.get('bindings',h);assert all(sha(f)==v for f,v in h.items());hash_counts[str(m)]=len(h)
    audit={'created':now(),'cells':82,'checks':checks,'metrics':metrics['rows'],'metric_candidate_minus_baseline':metric_delta,
           'historical_hash_counts':hash_counts,'new_api_calls':0,'new_renders':3,'all_content_leaf_styles_actions_tree_order_preserved':True,
           'no_whole_page_success_claim':True,'not_a_first_generation_result':True,'audit_implementation_sha256':sha(__file__)}
    with (D/'AUDIT_REPORT.json').open('x') as stream:json.dump(audit,stream,ensure_ascii=False,indent=2)
    print(checks);print(metric_delta)


if __name__=='__main__':run()
