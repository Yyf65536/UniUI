"""Independent changed-field, translation, source-position and metric audit."""
from pathlib import Path
from copy import deepcopy
from collections import Counter
import math,json
from viewport_v4.common import ROOT,read,sha,now

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
D=OUT/'offline-column-spacing45'


def indexed(local):
    nodes={}
    def walk(node,parent):
        assert node['id'] not in nodes
        nodes[node['id']]=(node,parent)
        for c in node.get('children',[]):walk(c,node['id'])
    for g in local['locals']:walk(g['root'],g['group_id'])
    return nodes


def union(boxes):
    return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]


def run():
    p=read(D/'PROTOCOL.json');result=read(D/'RESULTS.json');original=read(OLD/'PROTOCOL.json')
    assert all(sha(f)==h for f,h in p['inputs'].items())
    expected={(m,page,arm) for m in original['models'] for page in original['pages'] for arm in ('raw','full')}
    expected|={('gpt-5.6-terra',page,arm) for page in ('373','21') for arm in ('probe37_initial','probe44_initial')}
    assert len(result['rows'])==84 and {(r['model'],r['page'],r['arm']) for r in result['rows']}==expected
    assert Counter(r['status'] for r in result['rows'])=={'unchanged':73,'unavailable':4,'changed_rendered':7}
    checks=[]
    for row in result['rows']:
        if row['status']=='unavailable':assert row['candidate'] is None;continue
        before=Path(row['baseline']);after=Path(row['candidate']);proof=read(row['proof'])
        a=read(before/'local.json');b=read(after/'local.json');na,nb=indexed(a),indexed(b)
        assert na.keys()==nb.keys()
        parents={s['parent'] for s in proof['solutions']};moved={m['node'] for s in proof['solutions'] for m in s['child_moves']}
        for ident,(node,parent) in na.items():
            other,otherparent=nb[ident];assert parent==otherparent
            assert {k:v for k,v in node.items() if k not in ('style','children')}=={k:v for k,v in other.items() if k not in ('style','children')}
            assert [c['id'] for c in node.get('children',[])]==[c['id'] for c in other.get('children',[])]
            x,y=node.get('style',{}),other.get('style',{})
            different={k for k in x.keys()|y.keys() if (k in x)!=(k in y) or x.get(k)!=y.get(k)}
            assert different<=({'marginTop'} if ident in moved else set())|({'gap'} if ident in parents else set())
            assert all(type(y[k]) in (float,int) and math.isfinite(y[k]) and y[k]>=0 for k in different)
        restored=deepcopy(b);nr=indexed(restored)
        for c in reversed(proof['changes']):
            assert c['field'] in ('marginTop','gap')
            s=nr[c['node']][0]['style'];assert s[c['field']]==c['after']
            if c['before_present']:s[c['field']]=c['before']
            else:s.pop(c['field'])
        assert restored==a
        if row['status']=='unchanged':assert before==after and not proof['changes'];continue
        ac=read(before/'render/GeneratedScreen.json');bc=read(after/'render/GeneratedScreen.json')
        assert bc['typechecked'] and not bc['pageErrors']
        ag={r['id']:r for r in ac['diagnostics']['dslGeometry']};bg={r['id']:r for r in bc['diagnostics']['dslGeometry']}
        af={r['id']:r for r in ac['diagnostics']['dslTextFragments']};bf={r['id']:r for r in bc['diagnostics']['dslTextFragments']}
        assert ag.keys()==bg.keys() and af.keys()==bf.keys()
        translations={};observed=[]
        for solution in proof['solutions']:
            for move in solution['child_moves']:
                for ident in move['descendant_ids']:
                    assert ident not in translations,'OVERLAPPING_MEASURED_PROJECTIONS'
                    translations[ident]=move['translation_y']
            for w in solution['text_y_witnesses']:
                ident=w['node'];actual=union(bf[ident]['lineBoxes']);previous=union(af[ident]['lineBoxes']);source=w['source_box']
                cy=abs((actual[1]+actual[3]-source[1]-source[3])/2);ey=max(abs(actual[1]-source[1]),abs(actual[3]-source[3]))
                xy=math.hypot((actual[0]+actual[2]-source[0]-source[2])/2,(actual[1]+actual[3]-source[1]-source[3])/2)
                edge=max(abs(x-y) for x,y in zip(actual,source))
                observed.append({'node':ident,'source_box':source,'before_box':previous,'actual_box':actual,
                    'before_center_error_y':abs((previous[1]+previous[3]-source[1]-source[3])/2),
                    'after_center_error_y':cy,'after_edge_error_y':ey,'source_y_pass':cy<=8 and ey<=12,
                    'source_xy_pass':xy<=8 and edge<=12})
        max_error=0
        for ident,old in ag.items():
            new=bg[ident];dy=translations.get(ident,0);target=[old['box'][0],old['box'][1]+dy,old['box'][2],old['box'][3]+dy]
            error=max(abs(x-y) for x,y in zip(target,new['box']));max_error=max(max_error,error)
            # Fractional CSS layout provenance tolerance, not source gate tolerance.
            assert error<=1/32,(row['model'],row['page'],row['arm'],ident,error)
            assert old.get('text')==new.get('text')
            for k in ['fontSize','lineHeight','width','height']:assert old['css'].get(k)==new['css'].get(k)
        for ident,old in af.items():
            new=bf[ident];assert len(old['lineBoxes'])==len(new['lineBoxes'])
            dy=translations.get(ident,0)
            for a_box,b_box in zip(old['lineBoxes'],new['lineBoxes']):
                assert max(abs(x-y) for x,y in zip([a_box[0],a_box[1]+dy,a_box[2],a_box[3]+dy],b_box))<=1/32
        baseline_anchors=read(before/'evaluation/ANCHORS.json') if (before/'evaluation/ANCHORS.json').exists() else None
        anchors=read(after/'evaluation/ANCHORS.json')
        checks.append({'model':row['model'],'page':row['page'],'arm':row['arm'],'parents':sorted(parents),
            'only_recorded_spacing_changes':True,'all_capture_footprints_unchanged':True,'max_translation_error':max_error,
            'text_observations':observed,'all_repaired_text_y_pass':all(o['source_y_pass'] for o in observed),
            'geometry_issues':[row['old_strong_issues'],row['new_strong_issues']],
            'whole_page_geometry_pass':row['measurement']['geometry_pass'],
            'whole_page_anchor_pass':anchors['anchor_gate_pass'],
            'label_passes_before':baseline_anchors['label_passes'] if baseline_anchors else None,
            'label_passes_after':anchors['label_passes'],'label_n':anchors['label_denominator']})
    mp=read(D/'metrics/PROTOCOL.json');assert all(sha(f)==h for f,h in mp['inputs'].items())
    assert all(sha(f)==h for f,h in mp['weights'].items())
    metrics=read(D/'metrics/RESULTS.json')['rows'];assert len(metrics)==14
    for row in metrics:assert row['measurement_status']=='evaluated' and len(row['metrics'])==14
    deltas=[]
    for a,b in zip(metrics[::2],metrics[1::2]):
        assert a['model']==b['model'] and a['page']==b['page'] and a['arm'].split('/')[0]==b['arm'].split('/')[0]
        deltas.append({'model':a['model'],'page':a['page'],'arm':a['arm'].split('/')[0],
            'n':1,'candidate_minus_baseline':{k:b['metrics'][k]-v for k,v in a['metrics'].items()}})
    hc={}
    for f in [OLD/'FREEZE.json',OUT/'openai-unified-probe37/FREEZE.json',OUT/'openai-source-advance-probe44/FREEZE.json',
              ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        h=read(f);h=h.get('bindings',h);assert all(sha(p)==v for p,v in h.items());hc[str(f)]=len(h)
    audit={'created':now(),'cells':84,'changed_rendered':7,'unavailable':4,'checks':checks,
        'metrics':metrics,'metric_candidate_minus_baseline':deltas,'historical_hash_counts':hc,
        'new_api_calls':0,'new_renders':7,'not_first_generation':True,'no_model_pooling':True,
        'no_general_stability_claim':True,'implementation_sha256':sha(__file__)}
    with (D/'AUDIT_REPORT.json').open('x') as f:json.dump(audit,f,ensure_ascii=False,indent=2,allow_nan=False)
    print([{k:r[k] for k in ['model','page','arm','all_repaired_text_y_pass','geometry_issues','whole_page_anchor_pass']} for r in checks])


if __name__=='__main__':run()
