#!/usr/bin/env python3
"""Reproduce exploratory analysis from saved inputs only. Requires NumPy; no APIs."""
from pathlib import Path
import collections, hashlib, json, math
import numpy as np
ROOT=Path(__file__).resolve().parent
D=json.loads((ROOT/'analysis_input.json').read_text())
ARMS=['image_only','raw_perception','raw_perception_budget','no_visual_feedback']
METRICS=list(D['html_expected_metrics'])
LOWER={k for k,v in D['html_expected_metrics'].items() if v['direction']=='lower'}
B=10000;SEED=20261118;TOL=1e-10
index={(r['domain'],r['arm'],r['page']):r for r in D['rows']}
def finite(x):return isinstance(x,(int,float)) and math.isfinite(x)
def valid(r,k):return r['status'] in ['rendered','success'] and finite(r['metrics'].get(k))
def paired(domain,arm,k,predicate=None):
    pages=[];a=[];b=[]
    candidates=D['html_common_pages'] if domain=='html' else [str(x) for x in range(1,229)]
    for p in sorted(candidates,key=int):
        full=index[domain,'full',p];base=index[domain,arm,p]
        if predicate and not predicate(full):continue
        rows=[index[domain,x,p] for x in ARMS+['full']] if domain=='html' else [full,base]
        if all(valid(r,k) for r in rows):pages.append(p);a.append(base['metrics'][k]);b.append(full['metrics'][k])
    return pages,np.asarray(a,float),np.asarray(b,float)
def estimate(p,a,b,tag,bootstrap=True):
    delta=b-a;n=len(delta)
    if not n:return dict(n=0)
    result=dict(n=n,pages=p,baseline=float(a.mean()),full=float(b.mean()),delta=float(delta.mean()))
    if bootstrap:
        seed=int.from_bytes(hashlib.sha256((str(SEED)+tag).encode()).digest()[:8],'big')
        rng=np.random.default_rng(seed);draws=[]
        for _ in range(B//500):draws.append(delta[rng.integers(0,n,(500,n))].mean(axis=1))
        result['paired_bootstrap_95']=np.quantile(np.concatenate(draws),[.025,.975]).tolist()
    pos=int(np.sum(delta>TOL));neg=int(np.sum(delta < -TOL));tie=n-pos-neg;nt=pos+neg
    result.update(positive=pos,negative=neg,ties=tie,sign_test_two_sided_p=min(1.,2*sum(math.comb(nt,i) for i in range(min(pos,neg)+1))/2**nt) if nt else 1.)
    return result
def holm(values):
    order=sorted(values,key=values.get);res={};prev=0.
    for i,k in enumerate(order):prev=max(prev,min(1.,values[k]*(len(order)-i)));res[k]=prev
    return res
primary={};sensitivity={}
for domain in ['html','mobile']:
    primary[domain]={};pvalues={}
    for arm in ARMS:
        primary[domain][arm]={}
        for k in METRICS:
            p,a,b=paired(domain,arm,k);s=estimate(p,a,b,domain+arm+k)
            expected=D['html_expected_comparisons'][arm][k] if domain=='html' else D['mobile_expected'][arm][k]
            assert s['n']==expected['n'] and abs(s['delta']-expected['delta'])<1e-10,(domain,arm,k)
            if domain=='html':
                for name,arr in [(arm,a),('full',b)]:assert abs(float(arr.mean())-D['html_expected_metrics'][k]['means'][name])<1e-10
            primary[domain][arm][k]=s;pvalues[arm+'|'+k]=s['sign_test_two_sided_p']
    adjusted=holm(pvalues);assert len(adjusted)==56
    for key,p in adjusted.items():arm,k=key.split('|');primary[domain][arm][k]['holm_p_within56']=p
    sensitivity[domain]={}
    fields=['source_stratum','provider_stratum'] if domain=='html' else ['source_stratum']
    for field in fields:
        values=sorted({r[field] for r in D['rows'] if r['domain']==domain})
        for value in values:
            key=field+':'+value;sensitivity[domain][key]={}
            for arm in ['raw_perception_budget','no_visual_feedback']:
                sensitivity[domain][key][arm]={}
                for k in METRICS:
                    p,a,b=paired(domain,arm,k,lambda r:r[field]==value)
                    sensitivity[domain][key][arm][k]=estimate(p,a,b,domain+arm+k+key)
    print(domain,'paired estimates verified against frozen report',flush=True)

def aggregate(rows):
    usage=[r for r in rows if finite(r['input_tokens']) and finite(r['output_tokens'])]
    times=[r['wall_seconds'] for r in rows if finite(r['wall_seconds'])]
    return dict(physical_requests=len(rows),logical_calls=len({r['logical_call'] for r in rows}),
        known_usage_requests=len(usage),missing_usage_requests=len(rows)-len(usage),
        input_tokens=sum(r['input_tokens'] for r in usage),output_tokens=sum(r['output_tokens'] for r in usage),
        known_request_seconds=sum(times),median_request_seconds=float(np.median(times)) if times else None,
        p95_request_seconds=float(np.quantile(times,.95)) if times else None,timing_records=len(times),
        noninitial_physical_attempts=sum((r.get('physical_attempt') or 1)>1 for r in rows),
        higher_output_tier_requests=sum((r.get('budget_tier') or 0)>0 for r in rows),
        billed_amount_known_requests=sum(r['amount_usd'] is not None for r in rows),
        outcomes=dict(collections.Counter(r['outcome'] for r in rows)),
        response_models=dict(collections.Counter(r['response_model'] for r in rows)),
        first_start=min(r['started_utc'] for r in rows),last_end=max(r['ended_utc'] for r in rows),
        observed_output_caps=sorted({r['wire_max_tokens'] for r in rows}))
accounting={}
for domain in ['html','mobile']:
    rows=[r for r in D['requests'] if r['domain']==domain]
    accounting[domain]=dict(total=aggregate(rows),categories={k:aggregate([r for r in rows if r['category']==k]) for k in sorted({r['category'] for r in rows})},providers={k:aggregate([r for r in rows if r['provider']==k]) for k in sorted({r['provider'] for r in rows})})
assert accounting['html']['total']['input_tokens']==79534939
assert accounting['html']['total']['output_tokens']==82577913
assert accounting['html']['total']['physical_requests']==7948
mobile_requests = [r for r in D['requests'] if r['domain'] == 'mobile']
assert len({r['request_id'] for r in mobile_requests}) == len(mobile_requests) == 2795
assert {int(r['page']) for r in mobile_requests} == set(range(1, 229))
accounting['mobile']['screen_groups'] = {
    'first85': aggregate([r for r in mobile_requests if int(r['page']) <= 85]),
    'remaining143': aggregate([r for r in mobile_requests if int(r['page']) > 85]),
}
assert accounting['mobile']['screen_groups']['first85']['physical_requests'] == 1003
assert accounting['mobile']['screen_groups']['remaining143']['physical_requests'] == 1792
stage_groups = {
    'UniUI': ('source_grouping', 'structured_shallow', 'structured_local', 'structured_model_feedback'),
    'direct_raw_with_feedback': ('raw_initial', 'raw_feedback_increment'),
    'image_only': ('image_initial',),
}
mobile = accounting['mobile']
mobile['trajectories'] = {
    name: aggregate([r for r in mobile_requests if r['category'] in stages])
    for name, stages in stage_groups.items()
}
for field in ('physical_requests', 'input_tokens', 'output_tokens'):
    assert sum(t[field] for t in mobile['trajectories'].values()) == mobile['total'][field]
assert mobile['total']['known_usage_requests'] == mobile['total']['timing_records'] == 2795
assert (mobile['total']['input_tokens'], mobile['total']['output_tokens']) == (36778021, 16780051)
cases=[]
for domain in ['html','mobile']:
    arm='raw_perception_budget' if domain=='html' else 'no_visual_feedback'
    p,a,b=paired(domain,arm,'ssim_rgb_fullframe_v1');i=int(np.argmin(b-a))
    cases.append(dict(domain=domain,kind='largest_rgb_ssim_regression',page=p[i],comparator=arm,baseline=float(a[i]),full=float(b[i]),delta=float(b[i]-a[i]),selection='Smallest Full-minus-comparator RGB SSIM in the declared paired set; numeric page id breaks ties.'))
    rows=sorted([r for r in D['failures'] if r['domain']==domain and r['arm']=='full'],key=lambda x:int(x['page']))
    cases.append(dict(domain=domain,kind='lowest_id_full_failure',page=rows[0]['page'],error=rows[0]['error'],selection='Smallest numeric page ID among Full failures; not a representative frequency estimate.'))
result=dict(as_of=D['config']['as_of'],source_input_sha256=hashlib.sha256((ROOT/'analysis_input.json').read_bytes()).hexdigest(),new_api_calls=0,new_renders=0,
    method=dict(kind='exploratory_post_hoc',unit='paired source page conditional on saved success/finite values',bootstrap='percentile, paired page resampling with replacement',bootstrap_repetitions=B,seed=SEED,
        multiplicity='Exact two-sided sign tests excluding abs(delta)<=1e-10 ties; Holm across 14 metrics x 4 comparators =56 tests separately in each domain.',
        ci_interpretation='Pointwise95% mean-difference intervals are not multiplicity-adjusted. Sign tests concern the probability of a positive versus negative difference, not the mean.',
        limitations='No app/site cluster correction: verified cluster IDs absent. No repeat-run/generation-variance estimate. Development exposure, reused controls, conditional success, and provider/page confounding remain. Sensitivity intervals descriptive; no additional significance declarations.',
        software={'python':'3.12 (analysis environment)','numpy':np.__version__}),primary=primary,sensitivity=sensitivity,accounting=accounting,cases=cases)
(ROOT/'analysis_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
for domain in ['html','mobile']:
    print(domain,'accounting',accounting[domain]['total'])
    for arm in ['raw_perception_budget','no_visual_feedback']:
        print(domain,arm,{k:{x:primary[domain][arm][k][x] for x in ['n','delta','paired_bootstrap_95','holm_p_within56']} for k in ['ssim_rgb_fullframe_v1','lpips_alex_v01']})
print('All112 primary paired comparisons match frozen n and means; no experiment rerun.')
