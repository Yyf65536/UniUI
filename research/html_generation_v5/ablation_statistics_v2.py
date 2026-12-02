"""Declared paired SSIM contrasts; no pooling or implicit missing-value imputation."""
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
from viewport_v4.common import ROOT,read,save,sha

OUT=ROOT/'outputs/html20-ablation-suite-20261110'
CONTRASTS=[
 ('full_vs_image','g1c1_full','image_only'),('full_vs_raw','g1c1_full','raw_perception'),
 ('full_vs_image_feedback','g1c1_full','image_only_feedback'),('full_vs_raw_feedback','g1c1_full','raw_perception_feedback'),
 ('full_vs_image_budget','g1c1_full','image_only_budget'),('full_vs_raw_budget','g1c1_full','raw_perception_budget'),
 ('full_vs_curated_html','g1c1_full','g1c1_direct_groups'),
 ('dsl_vs_html_F0','g1c1_raw','g1c1_direct_initial'),('dsl_vs_html_F1','g1c1_generated','g1c1_direct_groups'),
 ('full_vs_no_crop','g1c1_full','g1c0_full'),('full_vs_no_explicit_grouping','g1c1_full','g0c1_full'),
 ('full_vs_no_group_or_crop','g1c1_full','g0c0_full'),('template_vs_model_backend','g1c1_full','dsl_model_backend'),
 ('full_vs_no_structural_repair','g1c1_full','no_structural_repair')]


def paired(values):
    d=np.array(values,dtype=float);n=len(d)
    if not n:return dict(n=0,mean_delta=None,p_two_sided=None,ci95=None)
    boot=d[np.random.default_rng(20261110).integers(0,n,(20000,n))].mean(axis=1)
    # Exact paired sign-flip distribution, feasible for n <= 20.
    sums=np.array([0.])
    for x in d:sums=np.concatenate([sums+x,sums-x])
    p=float(np.mean(abs(sums)>=abs(d.sum())-1e-12))
    return dict(n=n,mean_delta=float(d.mean()),ci95=np.quantile(boot,[.025,.975]).tolist(),p_two_sided=p,
                standardized_paired_dz=float(d.mean()/d.std(ddof=1)) if n>1 and d.std(ddof=1)>0 else None)


def plan():
    f=OUT/'STATISTICAL_PLAN_V2.json'
    if f.exists():return
    save(f,dict(created_utc=datetime.now(timezone.utc).isoformat(),contrasts=CONTRASTS,primary_metric='ssim_gray_fullframe_v1',
        extra_primary='D_by_F at G1C1: (DSL generated-raw) - (HTML corrected-initial)',
        multiplicity='Holm family of15 contrasts separately for each model. Other13 metrics descriptive with paired bootstrap intervals, no selective significance reporting.',
        uncertainty='20,000 paired bootstrap replicates, seed20261110; exact paired sign-flip p-values. Report n and success separately. Missing renders are not imputed as measured SSIM0.',
        failure_bounds='Also report full20 SSIM mean bounds with each unavailable output ranging-1..1 (mathematical SSIM range); these are sensitivity bounds, not fabricated observations.',
        interpretation='Exploratory development-cohort analysis. This plan was written after historical results and the control pilot, before fresh factorial expansion; not a claim of fully preregistered or heldout confirmation.',
        implementation=str(Path(__file__).resolve()),implementation_sha256=sha(Path(__file__).resolve())))


def main():
    p=read(OUT/'STATISTICAL_PLAN_V2.json');assert p['implementation_sha256']==sha(Path(__file__).resolve())
    result=read(OUT/'RESULTS_CURRENT.json');assert result['status']=='render_metric_table_complete'
    stats=[]
    for model in result['models']:
        m=model['model'];table={(r['arm'],r['page']):r for r in result['rows'] if r['model']==m};rows=[]
        def value(a,page):
            r=table.get((a,page),{});return (r.get('metrics') or {}).get('ssim_gray_fullframe_v1')
        for name,a,b in CONTRASTS:
            pages=[pg for pg in result['pages'] if value(a,pg) is not None and value(b,pg) is not None]
            rows.append(dict(name=name,left=a,right=b,pages=pages,**paired([value(a,pg)-value(b,pg) for pg in pages])))
        names=['g1c1_generated','g1c1_raw','g1c1_direct_groups','g1c1_direct_initial']
        pages=[pg for pg in result['pages'] if all(value(a,pg) is not None for a in names)]
        rows.append(dict(name='D_by_F',pages=pages,**paired([sum(s*value(a,pg) for s,a in zip([1,-1,-1,1],names)) for pg in pages])))
        valid=sorted([r for r in rows if r['p_two_sided'] is not None],key=lambda r:r['p_two_sided']);running=0
        for i,r in enumerate(valid):
            running=max(running,min(1.,(15-i)*r['p_two_sided']));r['holm_adjusted_p']=running
        bounds={}
        for arm in model['arms']:
            values=[value(arm,pg) for pg in result['pages'] if value(arm,pg) is not None];n=len(values)
            bounds[arm]=dict(observed=n,missing=20-n,mean_if_missing_all_minus1=(sum(values)-(20-n))/20,mean_if_missing_all1=(sum(values)+20-n)/20)
        stats.append(dict(model=m,contrasts=rows,failure_sensitivity_bounds=bounds))
    save(OUT/'PAIRED_STATISTICS_V2.json',dict(models=stats,plan_sha256=sha(OUT/'STATISTICAL_PLAN_V2.json'),results_sha256=sha(OUT/'RESULTS_CURRENT.json'),model_pooling=False,
        limitation='Conditional complete-pair quality analyses must be read together with failure rates and bounds. Repeated development on20 pages limits generalization.'))
    print('PAIRED_STATISTICS_COMPLETE',flush=True)


if __name__=='__main__':
    import sys
    plan() if '--plan' in sys.argv else main()
