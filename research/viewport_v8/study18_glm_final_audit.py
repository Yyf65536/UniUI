"""Independent GLM arm closure; DeepSeek still running, no new requests."""
import math
import itertools
from collections import Counter
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
N=ROOT/'outputs/viewport-v8-repair-ablation-20261105/fixed20-within-model-study-18-inputbinding1'

def run(snapshot_path):
    path=Path(snapshot_path);d=read(path);protocol=read(N/'PROTOCOL.json');frozen=read(N/'FREEZE.json')
    assert all(sha(p)==h for p,h in frozen.items())
    rows=d['rows'];lookup={(r['model'],r['page'],r['arm']):r for r in rows}
    assert len(rows)==len(lookup)==200 and set(lookup)==set(itertools.product(protocol['models'],protocol['pages'],protocol['arms']))
    arithmetic=0
    for pair in d['paired_available_metrics']:
        for name,s in pair['metrics'].items():
            model,other=pair['model'],pair['other_arm']
            pages=[p for p in protocol['pages'] if all(lookup[model,p,a]['metrics'] is not None and type(lookup[model,p,a]['metrics'][name]) in (int,float) and math.isfinite(lookup[model,p,a]['metrics'][name]) for a in ('full',other))]
            assert pages==s['pages'] and len(pages)==s['n']
            a=[lookup[model,p,'full']['metrics'][name] for p in pages];b=[lookup[model,p,other]['metrics'][name] for p in pages]
            expected={'full_mean':sum(a)/len(a) if a else None,'other_mean':sum(b)/len(b) if b else None,'paired_full_minus_other_mean':sum(x-y for x,y in zip(a,b))/len(a) if a else None}
            for key,value in expected.items():assert s[key] is None if value is None else math.isclose(s[key],value,rel_tol=1e-12,abs_tol=1e-12)
            arithmetic+=1
    model='glm-5.3-flash';arms={};hashes={str(path):sha(path)}
    for arm in protocol['arms']:
        rs=[lookup[model,p,arm] for p in protocol['pages']]
        assert all(r['measured_availability'] in ('evaluable','unavailable') for r in rs)
        for r in rs:
            if r['measured_availability']=='unavailable':assert r['metrics'] is None;continue
            assert len(r['metrics'])==14
            assert sha(r['metric_receipt'])==r['metric_receipt_sha256'];hashes[r['metric_receipt']]=r['metric_receipt_sha256']
            cm=r['common_measurement'];assert sha(cm['receipt'])==cm['receipt_sha256'];hashes[cm['receipt']]=cm['receipt_sha256']
        names=next(r['metrics'] for r in rs if r['metrics']).keys();means={}
        for name in names:
            valid=[r for r in rs if r['metrics'] is not None and type(r['metrics'][name]) in (int,float) and math.isfinite(r['metrics'][name])]
            means[name]={'n':len(valid),'pages':[r['page'] for r in valid],'mean':sum(r['metrics'][name] for r in valid)/len(valid) if valid else None}
        arms[arm]={'denominator':20,'evaluable':sum(r['measured_availability']=='evaluable' for r in rs),'unavailable':sum(r['measured_availability']=='unavailable' for r in rs),'means_on_own_evaluable_pages':means,
            'geometry_pass':sum(bool(r['common_measurement'] and r['common_measurement']['result'].get('geometry_pass')) for r in rs),
            'anchor_pass':sum(bool(r['common_measurement'] and r['common_measurement']['result'].get('anchor_gate_pass')) for r in rs),
            'automated_conformance_pass':sum(r.get('automated_conformance_pass') is True for r in rs)}
        if arm in ('full','direct_rn'):arms[arm]['first_generation_evaluable']=sum(r.get('first_generation_evaluable') is True for r in rs)
    first=[]
    for page in protocol['pages']:
        r=lookup[model,page,'full'];folder=N/model/'full'/('page-'+page)
        accepted=[read(p) for p in folder.glob('*-*/ACCEPTED.json')]
        groups=len(read(N/'SOURCES.json')[page]['preflight']['groups']);expected_stages=math.ceil(groups/12)+math.ceil(groups/3)
        is_first=r['measured_availability']=='evaluable' and len(accepted)==expected_stages and all(s['attempt']==1 for s in accepted)
        assert is_first==r['first_generation_evaluable']
        if is_first:first.append(page)
    ledger={}
    for arm in ('full','direct_rn'):
        p=N/model/arm/'requests.jsonl';events=[__import__('json').loads(x) for x in p.read_text().splitlines()];starts={e['request_id']:e for e in events if e['event']=='started'};ends={e['request_id']:e for e in events if e['event']!='started'}
        assert starts.keys()==ends.keys();assert all(e['event']=='completed' for e in ends.values())
        assert len(starts)<=protocol['physical_caps_per_model'][arm]
        for rid,e in starts.items():
            req=read(e['request_file']);response=read(ends[rid]['response_file'])
            assert req['model']==model and req['endpoint']=='https://gateway.example.invalid/v1/chat/completions'
            assert req['max_output_tokens']==16384 and req['sdk_retries']==0
            assert response['model'] in protocol['reported_model_aliases'][model]
        ledger[arm]={'started':len(starts),'completed':len(ends),'failed':0,'open':0,'sha256':sha(p)};hashes[str(p)]=sha(p)
    failures=[]
    for page in protocol['pages']:
        for arm in ('full','direct_rn'):
            r=lookup[model,page,arm]
            if r['measured_availability']=='unavailable':failures.append({'page':page,'arm':arm,'generation':read(N/model/arm/('page-'+page)/'RESULT.json') if arm=='full' else None,'measurement':r['common_measurement']})
    result={'created':now(),'status':'GLM_complete_under_frozen_cap_DeepSeek_pending','model':model,'arms':arms,'first_full_pages':first,'ledger':ledger,'failures':failures,
        'within_model_paired_metrics':[p for p in d['paired_available_metrics'] if p['model']==model],
        'all200_cells_verified':True,'frozen_files_verified':len(frozen),'paired_metric_arithmetic_checks':arithmetic,'bindings':hashes,
        'new_api_calls':0,'not_a_cross_model_ranking':True,'not_independent_holdout':True,
        'limitations':['Budget exhaustion on full177 is not evidence of model refusal or an impossible page.',
        'Full/direct budgets and staged scaffolding differ; no isolated DSL causality claim.',
        'Shared GUIGroup is borrowed upstream.',
        'Quality includes renderable outputs failing geometry or source anchors.',
        'Automated conformance is not human visual acceptance.',
        'Feedback improves boundary counts while mean SSIM and LPIPS deteriorate against minus_feedback; no blanket quality improvement.']}
    save(N/'GLM_WITHIN_MODEL_AUDIT.v1.json',result)
    lines=['GLM fixed20 within-model results (DeepSeek pending)','', 'Same frozen20 pages; historical results intact. No extra requests. Full110 and direct20 physical calls, all terminal; full177 hit cap.']
    for arm,a in arms.items():lines.append(f"{arm}: evaluable {a['evaluable']}/20; geometry {a['geometry_pass']}/20; source anchors {a['anchor_pass']}/20; automated conformance {a['automated_conformance_pass']}/20; first-evaluable {a.get('first_generation_evaluable','inherited output; no new generation')}")
    lines+=['','All14 own-evaluable means (metric:n:mean):']
    for arm,a in arms.items():
        lines += [arm]+[f"  {k}: n={v['n']}, mean={v['mean']}" for k,v in a['means_on_own_evaluable_pages'].items()]
    lines+=['','All14 same-model paired means:']
    for p in result['within_model_paired_metrics']:
        lines.append('full vs '+p['other_arm'])
        lines += [f"  {k}: n={v['n']}, full={v['full_mean']}, other={v['other_mean']}, paired difference={v['paired_full_minus_other_mean']}" for k,v in p['metrics'].items()]
    lines+=['']+result['limitations'];(N/'GLM_WITHIN_MODEL_REPORT.v1.txt').write_text('\n'.join(lines)+'\n')
    print({'arms':{a:{k:v for k,v in r.items() if k!='means_on_own_evaluable_pages'} for a,r in arms.items()},'ledger':ledger,'paired_checks':arithmetic})

if __name__=='__main__':
    import sys
    run(sys.argv[1])
