"""Independent field, render, wrap, metric and historical binding audit."""
from pathlib import Path
from copy import deepcopy
from collections import Counter
from viewport_v4.common import ROOT, read, sha, now
from .offline_branch_capacity46 import save

OUT = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
D = OUT/'offline-branch-width47'
OLD = OUT/'fixed20-within-model-study-18-inputbinding1'


def indexed(local):
    nodes = {}
    def visit(n):
        assert n['id'] not in nodes
        nodes[n['id']] = n
        for c in n.get('children', []): visit(c)
    for g in local['locals']: visit(g['root'])
    return nodes


def run():
    p, r = read(D/'PROTOCOL.json'), read(D/'RESULTS.json')
    assert all(sha(f) == h for f,h in p['inputs'].items())
    expected = {(c['model'],c['page'],c['arm']) for c in read(OUT/'offline-branch-capacity46/RESULTS.json')['cells']}
    assert len(r['rows']) == 84 and {(c['model'],c['page'],c['arm']) for c in r['rows']} == expected
    assert Counter(c['status'] for c in r['rows']) == {'unchanged':79,'unavailable':4,'changed_rendered':1}
    checks = []
    for c in r['rows']:
        if c['status'] == 'unavailable': assert c['candidate'] is None;continue
        proof = read(c['proof']);before,after = Path(c['baseline']),Path(c['candidate'])
        local, revised = read(before/'local.json'), read(after/'local.json')
        restored = deepcopy(revised);ns = indexed(restored)
        allowed = {(s['branch'],'width') for s in proof['solutions']} | {(s['artwork'],'marginLeft') for s in proof['solutions']}
        for change in reversed(proof['changes']):
            assert (change['node'],change['field']) in allowed and change['before_present']
            style = ns[change['node']]['style'];assert style[change['field']] == change['after']
            style[change['field']] = change['before']
        assert restored == local
        if c['status'] == 'unchanged': assert local == revised and not proof['changes'];continue
        bc,ac = read(before/'render/GeneratedScreen.json'),read(after/'render/GeneratedScreen.json')
        assert ac['typechecked'] and not ac['pageErrors']
        bg,ag = ({n['id']:n for n in cap['diagnostics']['dslGeometry']} for cap in (bc,ac))
        bf,af = ({n['id']:n for n in cap['diagnostics']['dslTextFragments']} for cap in (bc,ac))
        assert bg.keys() == ag.keys() and bf.keys() == af.keys()
        target_ids = {t['node'] for s in proof['solutions'] for t in s['targets']}
        groups = {s['group'] for s in proof['solutions']}
        for ident in bg:
            assert bg[ident].get('text') == ag[ident].get('text')
            for k in ('fontSize','lineHeight','fontFamily','fontWeight','color'):
                assert bg[ident]['css'].get(k) == ag[ident]['css'].get(k)
            if ident.split('__')[0] not in groups: assert bg[ident] == ag[ident]
        for ident in bf:
            if ident in target_ids:
                assert len(bf[ident]['lineBoxes']) > 1 and len(af[ident]['lineBoxes']) == 1
            else: assert len(bf[ident]['lineBoxes']) == len(af[ident]['lineBoxes'])
        artchecks=[]
        for solution in proof['solutions']:
            ident = solution['artwork'];b,a = bg[ident]['box'],ag[ident]['box']
            assert b[0] == a[0] and b[2] == a[2] and b[3]-b[1] == a[3]-a[1]
            artchecks.append({'node':ident,'before':b,'after':a,'x_width_height_unchanged':True,
                              'vertical_reflow':a[1]-b[1]})
        anchors = read(after/'evaluation/ANCHORS.json')
        checks.append({k:c[k] for k in ('model','page','arm')} | {'only_proven_width_margin_edits':True,
            'unchanged_group_geometry_outside_repaired_group':True,'artwork':artchecks,
            'targets_one_line':sorted(target_ids),'geometry_issues':[c['old_strong_issues'],c['new_strong_issues']],
            'whole_page_geometry_pass':c['measurement']['geometry_pass'],
            'whole_page_anchor_pass':anchors['anchor_gate_pass'],'label_passes':anchors['label_passes']})
    mp = read(D/'metrics/PROTOCOL.json')
    assert all(sha(f)==h for f,h in mp['inputs'].items()) and all(sha(f)==h for f,h in mp['weights'].items())
    metrics = read(D/'metrics/RESULTS.json')['rows'];assert len(metrics)==2
    assert all(m['measurement_status']=='evaluated' and len(m['metrics'])==14 for m in metrics)
    delta = {k:metrics[1]['metrics'][k]-v for k,v in metrics[0]['metrics'].items()}
    history={}
    for f in [OLD/'FREEZE.json',OUT/'openai-unified-probe37/FREEZE.json',OUT/'openai-source-advance-probe44/FREEZE.json',
              ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        b=read(f);b=b.get('bindings',b);assert all(sha(k)==v for k,v in b.items());history[str(f)]=len(b)
    save(D/'AUDIT_REPORT.json',{'created':now(),'checks':checks,'metrics':metrics,'candidate_minus_baseline':delta,
        'historical_hash_counts':history,'new_api_calls':0,'new_renders':1,'not_first_generation':True,
        'n':1,'scope':'one changed OpenAI saved development output; no new GLM/DeepSeek improvement demonstrated',
        'implementation_sha256':sha(__file__)})
    print(checks);print(delta)


if __name__=='__main__':run()
