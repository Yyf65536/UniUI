"""Verify actual pure horizontal translations, unchanged gates and full metrics."""
from pathlib import Path
from copy import deepcopy
from collections import Counter
from viewport_v4.common import ROOT, read, sha, now
from .offline_branch_capacity46 import save
from .offline_branch_width47_audit import indexed

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
D=OUT/'offline-wrapper-translation48'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'


def run():
    p,r=read(D/'PROTOCOL.json'),read(D/'RESULTS.json')
    assert all(sha(f)==h for f,h in p['inputs'].items())
    prior=read(OUT/'offline-branch-width47/RESULTS.json')['rows']
    assert len(r['rows'])==84 and {(c['model'],c['page'],c['arm']) for c in r['rows']}=={(c['model'],c['page'],c['arm']) for c in prior}
    assert Counter(c['status'] for c in r['rows'])=={'unchanged':78,'unavailable':4,'changed_rendered':2}
    checks=[]
    for c in r['rows']:
        if c['status']=='unavailable':assert c['candidate'] is None;continue
        proof=read(c['proof']);before,after=Path(c['baseline']),Path(c['candidate'])
        local,revised=read(before/'local.json'),read(after/'local.json')
        restored=deepcopy(revised);nodes=indexed(restored);roots={s['root'] for s in proof['solutions']}
        for change in reversed(proof['changes']):
            assert change['node'] in roots and change['field'] in ('paddingLeft','paddingRight','justifyContent','alignItems')
            s=nodes[change['node']]['style'];assert s[change['field']]==change['after']
            if change['before_present']:s[change['field']]=change['before']
            else:s.pop(change['field'])
        assert restored==local
        if c['status']=='unchanged':assert local==revised and not proof['changes'];continue
        bc,ac=read(before/'render/GeneratedScreen.json'),read(after/'render/GeneratedScreen.json')
        assert ac['typechecked'] and not ac['pageErrors']
        bg,ag=({n['id']:n for n in cap['diagnostics']['dslGeometry']} for cap in (bc,ac))
        bf,af=({n['id']:n for n in cap['diagnostics']['dslTextFragments']} for cap in (bc,ac))
        assert bg.keys()==ag.keys() and bf.keys()==af.keys()
        moves={}
        for s in proof['solutions']:
            for ident in s['descendants']:assert ident not in moves;moves[ident]=s['translation_x']
        max_error=0
        for ident,b in bg.items():
            a=ag[ident];dx=moves.get(ident,0);bb=b['box'];target=[bb[0]+dx,bb[1],bb[2]+dx,bb[3]]
            error=max(abs(x-y) for x,y in zip(target,a['box']));max_error=max(max_error,error)
            assert error<=1/32,(ident,error)
            assert a.get('text')==b.get('text')
            for key in ('fontSize','lineHeight','fontFamily','fontWeight','color','width','height'):
                assert a['css'].get(key)==b['css'].get(key),(ident,key)
        for ident,b in bf.items():
            a=af[ident];assert len(a['lineBoxes'])==len(b['lineBoxes'])
            dx=moves.get(ident,0)
            for bb,ab in zip(b['lineBoxes'],a['lineBoxes']):
                assert max(abs(x-y) for x,y in zip([bb[0]+dx,bb[1],bb[2]+dx,bb[3]],ab))<=1/32
        anchors=read(after/'evaluation/ANCHORS.json')
        checks.append({k:c[k] for k in ('model','page','arm')}|{'pure_horizontal_translation_verified':True,
            'max_translation_error':max_error,'all_sizes_fonts_line_counts_unchanged':True,
            'solutions':proof['solutions'],'geometry_issues':[c['old_strong_issues'],c['new_strong_issues']],
            'whole_page_anchor_pass':anchors['anchor_gate_pass'],'label_passes':anchors['label_passes']})
    mp=read(D/'metrics/PROTOCOL.json')
    assert all(sha(f)==h for f,h in mp['inputs'].items()) and all(sha(f)==h for f,h in mp['weights'].items())
    metrics=read(D/'metrics/RESULTS.json')['rows'];assert len(metrics)==4
    assert all(m['measurement_status']=='evaluated' and len(m['metrics'])==14 for m in metrics)
    deltas=[]
    for a,b in zip(metrics[::2],metrics[1::2]):
        assert a['model']==b['model'] and a['page']==b['page'] and a['arm'].split('/')[0]==b['arm'].split('/')[0]
        deltas.append({'model':a['model'],'page':a['page'],'arm':a['arm'].split('/')[0],'n':1,
                       'candidate_minus_baseline':{k:b['metrics'][k]-v for k,v in a['metrics'].items()}})
    history={}
    for f in [OLD/'FREEZE.json',OUT/'openai-unified-probe37/FREEZE.json',OUT/'openai-source-advance-probe44/FREEZE.json',
              ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        b=read(f);b=b.get('bindings',b);assert all(sha(k)==v for k,v in b.items());history[str(f)]=len(b)
    save(D/'AUDIT_REPORT.json',{'created':now(),'checks':checks,'metrics':metrics,'deltas':deltas,
        'historical_hash_counts':history,'new_api_calls':0,'new_renders':2,'not_first_generation':True,
        'no_model_pooling':True,'scope':'saved OpenAI development outputs; no new GLM/DeepSeek success demonstrated',
        'implementation_sha256':sha(__file__)})
    print([{k:c[k] for k in ('model','page','arm','geometry_issues','whole_page_anchor_pass','label_passes')} for c in checks]);print(deltas)


if __name__=='__main__':run()
