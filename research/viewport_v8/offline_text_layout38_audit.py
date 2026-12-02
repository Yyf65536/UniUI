"""Independent scope, unmodified-input, context-budget and line-count audit."""
from pathlib import Path
from collections import Counter
import json
from viewport_v4.common import ROOT,read,sha,now

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
PROBE=OUT/'openai-unified-probe37'
D=OUT/'offline-text-layout38'


def run():
    result=read(D/'RESULTS.json');protocol=read(OLD/'PROTOCOL.json')
    assert all(sha(p)==h for p,h in result['inputs'].items())
    hash_counts={}
    for manifest in [OLD/'FREEZE.json',PROBE/'FREEZE.json',ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        bindings=read(manifest);bindings=bindings.get('bindings',bindings)
        assert all(sha(p)==h for p,h in bindings.items());hash_counts[str(manifest)]=len(bindings)
    expected={(m,p,a) for m in protocol['models'] for p in protocol['pages'] for a in ['raw','full']}
    expected|={('gpt-5.6-terra',p,'probe37_initial') for p in ['373','21']}
    rows={(r['model'],r['page'],r['arm']):r for r in result['rows']}
    assert set(rows)==expected and len(result['rows'])==82
    originals={(r['model'],r['page'],r['arm']):r for r in read(OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json')['rows']}
    for p,r in read(PROBE/'PROGRESS.json')['pages'].items():originals['gpt-5.6-terra',p,'probe37_initial']=r
    counts=Counter();summary={};bindings={str(D/'RESULTS.json'):sha(D/'RESULTS.json'),str(Path(__file__)):sha(__file__)}
    for key,row in rows.items():
        source=originals[key];folder=source.get('render_folder')
        if not folder:
            assert row['status']=='unavailable' and row['diagnostic'] is None;counts['unavailable_cells']+=1;continue
        f=Path(folder);local=read(f/'local.json');d=read(row['diagnostic']);gate=read(f/'STRONG_GATE.json')
        nodes={}
        def walk(node):
            nodes[node['id']]=node
            for child in node.get('children',[]):walk(child)
        for group in local['locals']:walk(group['root'])
        texts={i:n for i,n in nodes.items() if n['kind']=='text'}
        assert len(d['text_nodes'])==len(texts) and {r['node'] for r in d['text_nodes']}==set(texts)
        assert d['gate_issues']==gate['issues'] and d['layout_gate_passed']==(not gate['issues'])
        for t in d['text_nodes']:
            assert t['text']==texts[t['node']]['text'] and t['requested_style']==texts[t['node']]['style']
            assert t['status']=='measured' or t['extra_lines'] is None
            if t['extra_lines'] is not None:assert t['extra_lines']==t['rendered_observed_lines']-t['source_observed_lines']
            for parent in t['ancestor_tracks']:assert parent['requested_style']==nodes[parent['node']]['style']
        counts['available_cells']+=1;counts['text_nodes_checked']+=len(texts)
        bindings[str(Path(row['diagnostic']))]=sha(row['diagnostic'])
    assert counts['available_cells']==78 and counts['unavailable_cells']==4
    context_counts=Counter()
    for c in result['contexts']:
        model,page,arm=c['model'],c['page'],c['arm']
        parent=PROBE/('page-'+page) if arm=='probe37_initial' else OLD/model/'full'/('page-'+page)
        accepted=read(parent/c['stage']/'ACCEPTED.json');assert c['accepted_attempt']==accepted['attempt']
        p=D/model/arm/('page-'+page)/(c['stage']+'-CORRECTION_PLAN.json');plan=read(p)
        diag=read(D/model/arm/('page-'+page)/'DIAGNOSTIC.json');ids=set(accepted['group_ids'])
        errors=[e for e in diag['gate_issues'] if e.get('group') in ids or e.get('node','').split('__')[0] in ids]
        status=('no_existing_gate_failure' if not errors else 'existing_single_correction_exhausted' if accepted['attempt']==2 else 'prepared_within_existing_single_correction')
        assert plan['status']==c['status']==status
        if status=='prepared_within_existing_single_correction':
            assert plan['request']['errors']==errors
            raw=read(parent/c['stage']/'v1.txt');assert plan['request']['previous_output']==raw
            assert plan['additional_attempts_allowed']==1 and not plan['network_authorized_by_this_function']
            assert c['request_prepared'] and c['exact_evidence_transported'] and c['unchanged_schema_and_model_budget']
            for t in plan['request']['measured_layout_evidence']:assert t in diag['text_nodes'] and t['group'] in ids
        else:assert plan['request'] is None and not c['request_prepared']
        assert not c['corrected_output_available'];context_counts[status]+=1
        bindings[str(p)]=sha(p)
    assert dict(context_counts)==result['request_counts']
    report={'created':now(),'counts':dict(counts),'context_counts':dict(context_counts),'hash_counts':hash_counts,
            'bindings':bindings,'new_api_calls':0,'new_renders':0,'output_mutation':False,
            'limitations':['35 eligible request payloads are offline artifacts, not authorization for35 calls.',
                'Existing successful generation/evaluation counts unchanged; no new layout pass claimed.',
                'Initial generation prompt remains unchanged; this repair preserves measured evidence for a bounded correction only.']}
    with (D/'AUDIT_REPORT.json').open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print(dict(counts),dict(context_counts))


if __name__=='__main__':run()
