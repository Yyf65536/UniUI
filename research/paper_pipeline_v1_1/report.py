"""Full denominators, separate models and per-metric paired arithmetic."""
import math
from statistics import fmean

LOWER = frozenset(('lpips_alex_v01','mae_rgb_01','rmse_rgb_01',
                   'deltaE2000_pixel_mean','deltaE2000_pixel_p95','matched_center_distance_diagonal'))


def finite(v):
    return type(v) in (int,float) and math.isfinite(v)


def summarize(rows, pages, models, arms, metric_names):
    index={(r['model'],r['page'],r['arm']):r for r in rows}
    expected={(m,p,a) for m in models for p in pages for a in arms}
    assert len(rows)==len(index)==len(expected) and set(index)==expected,'INCOMPLETE_OR_DUPLICATE_DENOMINATOR'
    assert len(metric_names)==len(set(metric_names))==14
    for row in rows:
        assert row['status'] in ('success','failed','not_run')
        if row['status']=='success':
            assert set(row['metrics'])==set(metric_names)
            assert all(v is None or finite(v) or (k=='psnr_rgb_db' and v=='+Infinity') for k,v in row['metrics'].items())
        else:
            assert row['metrics'] is None,'FAILED_OR_UNRUN_SCORES_MUST_BE_NULL'
    result={}
    for model in models:
        arm_stats={};pairs={}
        for arm in arms:
            subset=[index[model,p,arm] for p in pages]
            good=[r for r in subset if r['status']=='success']
            means={}
            for name in metric_names:
                eligible=[r for r in good if finite(r['metrics'][name])]
                means[name]=dict(n=len(eligible),pages=[r['page'] for r in eligible],
                    mean=fmean(r['metrics'][name] for r in eligible) if eligible else None,
                    nonfinite_pages=[r['page'] for r in good if r['metrics'][name]=='+Infinity'])
            arm_stats[arm]=dict(planned=len(pages),success=len(good),failed=sum(r['status']=='failed' for r in subset),
                not_run=sum(r['status']=='not_run' for r in subset),
                first_success=sum(r.get('first_generation_evaluable') is True for r in subset) if arm in ('full','direct_rn') else None,
                means=means)
        for other in arms:
            if other=='full':continue
            common=[p for p in pages if all(index[model,p,a]['status']=='success' for a in ('full',other))]
            paired={}
            for name in metric_names:
                selected=[p for p in common if all(finite(index[model,p,a]['metrics'][name]) for a in ('full',other))]
                a=[index[model,p,'full']['metrics'][name] for p in selected]
                b=[index[model,p,other]['metrics'][name] for p in selected]
                paired[name]=dict(n=len(selected),pages=selected,full_mean=fmean(a) if a else None,
                    other_mean=fmean(b) if b else None,full_minus_other=fmean(x-y for x,y in zip(a,b)) if a else None,
                    direction='lower' if name in LOWER else 'higher')
            pairs[other]=dict(common_n=len(common),common_pages=common,metrics=paired)
        result[model]=dict(arms=arm_stats,pairs=pairs)
    return dict(models=result,no_model_pooling=True,no_composite_score=True)
