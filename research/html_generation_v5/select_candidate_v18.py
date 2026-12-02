"""Apply the declared uniform-development acceptance gate to complete results."""
from datetime import datetime,timezone
from pathlib import Path
from statistics import mean
from viewport_v4.common import read,save,sha


def select(run,summary,baseline):
    current=read(summary);prior=read(baseline);plan=run/'DEVELOPMENT_PLAN.json'
    assert read(plan)['all20_development']
    assert not current['pending'] and len(current['rows'])==300
    rendered=all(r['render_status']=='rendered' for r in current['rows'])
    rows=[]
    for model,splits in current['models'].items():
        a=splits['all20']['full_vs_direct'];b=prior['models'][model]['all20']['full_vs_direct']
        gain=a['ssim_gray_fullframe_v1']['delta']-b['ssim_gray_fullframe_v1']['delta']
        own={r['page']:r['metrics'] for r in current['rows'] if r['model']==model and r['arm']=='full' and r.get('metrics')}
        old={r['page']:r['metrics'] for r in prior['rows'] if r['model']==model and r['arm']=='full' and r.get('metrics')}
        def own_change(metric):
            values=[own[p][metric]-old[p][metric] for p in own if p in old and isinstance(own[p].get(metric),(int,float)) and isinstance(old[p].get(metric),(int,float))]
            return (mean(values) if values else None),len(values)
        cf,cf_n=own_change('character_multiset_f1');lp,lp_n=own_change('lpips_alex_v01');ss,ss_n=own_change('ssim_gray_fullframe_v1')
        rows.append(dict(model=model,ssim=a['ssim_gray_fullframe_v1'],relative_ssim_change=gain,
            own_character_f1_change=cf,own_lpips_change=lp,own_ssim_change=ss,own_ssim_not_decreased=ss_n==20 and ss>=-1e-12,
            own_character_f1_paired_n=cf_n,own_lpips_paired_n=lp_n,
            relative_ssim_not_decreased=gain>=-1e-12,
            luna_minimum_relative_gain=(gain>=.003 if model=='gpt-5.6-luna' else True),
            content_guard=cf_n==20 and cf>=-.003,perceptual_guard=lp_n==20 and lp<=.003))
    passed=rendered and all(all(r[k] for k in ('relative_ssim_not_decreased','luna_minimum_relative_gain','content_guard','perceptual_guard','own_ssim_not_decreased')) for r in rows)
    out=run/'SELECTION.json';assert not out.exists()
    save(out,dict(decided_utc=datetime.now(timezone.utc).isoformat(),adopted=passed,
        all300_rendered=rendered,by_model=rows,
        rule='Apply DEVELOPMENT_PLAN unchanged against complete v11 all20; select one uniform method, never per-page/model best results. All20 are development; not held-out significance.',
        bindings={str(f):sha(f) for f in (summary,baseline,plan,Path(__file__).resolve())}))
    print(dict(adopted=passed,by_model=rows))


if __name__=='__main__':
    import sys
    select(*(Path(p).resolve() for p in sys.argv[1:]))
