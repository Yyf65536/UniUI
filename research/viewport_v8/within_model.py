"""Paired arithmetic for a future complete fixed-cohort arm table.

No model pooling, composite scores, inferred missing successes or API calls.
"""
import math,statistics
from collections import Counter


def summarize(rows,pages,models,arms,metric_names):
    assert len(pages)==len(set(pages)) and len(models)==len(set(models))
    expected={(m,p,a) for m in models for p in pages for a in arms}
    indexed={}
    for row in rows:
        key=(row['model'],row['page'],row['arm'])
        assert key in expected and key not in indexed,'unexpected or duplicate cell'
        assert row['status'] in ('success','failed','not_run')
        if row['status']!='success':assert row['metrics'] is None,'failed/unrun scores must be null'
        else:
            assert set(row['metrics'])==set(metric_names)
            assert all(type(v) in (int,float) and math.isfinite(v) for v in row['metrics'].values())
        indexed[key]=row
    assert set(indexed)==expected,'all planned cells must be explicit, including not_run'
    def means(rs):
        return {k:{'mean':statistics.fmean(r['metrics'][k] for r in rs) if rs else None,'n':len(rs)} for k in metric_names}
    results={}
    for model in models:
        summary={}
        for arm in arms:
            rs=[indexed[model,p,arm] for p in pages];counts=Counter(r['status'] for r in rs)
            good=[r for r in rs if r['status']=='success']
            summary[arm]={'planned_denominator':len(pages),'success':len(good),'failed':counts['failed'],
                'not_run':counts['not_run'],'success_rate':len(good)/len(pages) if not counts['not_run'] else None,
                'successful_set_means':means(good),'successful_pages':[r['page'] for r in good]}
        pairs={}
        for arm in arms:
            if arm=='full':continue
            common=[p for p in pages if all(indexed[model,p,a]['status']=='success' for a in ('full',arm))]
            a=[indexed[model,p,'full'] for p in common];b=[indexed[model,p,arm] for p in common]
            completed=[p for p in pages if all(indexed[model,p,x]['status']!='not_run' for x in ('full',arm))]
            outcomes=Counter(('full_success' if indexed[model,p,'full']['status']=='success' else 'full_failure')+'__'+
                             ('other_success' if indexed[model,p,arm]['status']=='success' else 'other_failure') for p in completed)
            pairs[arm]={'common_success_pages':common,'common_success_n':len(common),
                'full_means':means(a),'other_means':means(b),
                'paired_full_minus_other':{k:{'mean':statistics.fmean(x['metrics'][k]-y['metrics'][k] for x,y in zip(a,b)) if common else None,'n':len(common)} for k in metric_names},
                'paired_completed_n':len(completed),'paired_outcome_counts':dict(outcomes)}
        results[model]={'arms':summary,'within_model_pairs':pairs}
    return {'models':results,'models_pooled':False,'composite_score':None,
        'primary_unit':'same page and same model, paired arms',
        'failure_scores_null':True,'all_planned_cells_explicit':True}
