"""Apply the frozen per-model plan only to models with every endpoint closed."""
from pathlib import Path
from datetime import datetime,timezone
from viewport_v4.common import read,save,sha
from .ablation_statistics_v2 import OUT,CONTRASTS,paired

def main():
    plan=read(OUT/'STATISTICAL_PLAN_V2.json')
    assert sha(plan['implementation'])==plan['implementation_sha256']
    result=read(OUT/'RESULTS_CURRENT.json');models=[];pending=[]
    for item in result['models']:
        model=item['model'];source=[r for r in result['rows'] if r['model']==model]
        incomplete=[r for r in source if r['render_status'] in ['not_run','suspended_funding'] or r['measurement_status']=='pending']
        if incomplete:
            pending.append(dict(model=model,incomplete_cells=len(incomplete)));continue
        table={(r['arm'],r['page']):r for r in source}
        def value(a,p):return (table[(a,p)].get('metrics') or {}).get('ssim_gray_fullframe_v1')
        contrasts=[]
        for name,a,b in CONTRASTS:
            pages=[p for p in result['pages'] if value(a,p) is not None and value(b,p) is not None]
            contrasts.append(dict(name=name,left=a,right=b,pages=pages,**paired([value(a,p)-value(b,p) for p in pages])))
        names=['g1c1_generated','g1c1_raw','g1c1_direct_groups','g1c1_direct_initial']
        pages=[p for p in result['pages'] if all(value(a,p) is not None for a in names)]
        contrasts.append(dict(name='D_by_F',pages=pages,**paired([sum(s*value(a,p) for s,a in zip([1,-1,-1,1],names)) for p in pages])))
        ordered=sorted([r for r in contrasts if r['p_two_sided'] is not None],key=lambda r:r['p_two_sided']);running=0
        for i,r in enumerate(ordered):
            running=max(running,min(1.,(15-i)*r['p_two_sided']));r['holm_adjusted_p']=running
        bounds={}
        for arm in item['arms']:
            values=[value(arm,p) for p in result['pages'] if value(arm,p) is not None];n=len(values)
            bounds[arm]=dict(observed=n,missing=20-n,mean_if_missing_all_minus1=(sum(values)-(20-n))/20,mean_if_missing_all1=(sum(values)+20-n)/20)
        models.append(dict(model=model,contrasts=contrasts,failure_sensitivity_bounds=bounds))
    save(OUT/'COMPLETED_MODEL_STATISTICS.json',dict(updated_utc=datetime.now(timezone.utc).isoformat(),status='complete_models_only',models=models,pending_models=pending,
        plan_sha256=sha(OUT/'STATISTICAL_PLAN_V2.json'),results_sha256=sha(OUT/'RESULTS_CURRENT.json'),implementation_sha256=sha(Path(__file__).resolve()),
        limitation='Uses the unchanged declared15-contrast Holm family, exact sign-flip and paired bootstrap implementation separately for each wholly completed model. Funding-suspended models receive no partial-cohort significance claims. Complete-pair quality remains conditional on render success and must be read with failure bounds; original20 are development data.'))
    print('COMPLETED_MODEL_STATISTICS',[m['model'] for m in models],pending,flush=True)

if __name__=='__main__':main()
