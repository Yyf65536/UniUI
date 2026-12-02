"""Apply the predeclared three-page surface/text-line-contract pilot gate."""
from statistics import mean
from pathlib import Path
from viewport_v4.common import read, save, sha
from paper_pipeline_html_v1.generation_summary import compare


def select(run, summary, baseline):
    plan = read(run/'DEVELOPMENT_PLAN.json'); pages = plan['pilot_pages']
    protocol = read(run/'PROTOCOL.json'); current = read(summary); prior = read(baseline)
    observed = [r for r in current['rows'] if r['page'] in pages]
    assert len(observed) == len(pages)*len(protocol['models'])*5
    success = all(r['render_status'] == 'rendered' for r in observed)
    result = []
    for model in protocol['models']:
        def arm(report, name):
            return {r['page']: r for r in report['rows'] if r['model'] == model and r['page'] in pages and r['arm'] == name}
        new = compare(arm(current, 'full'), arm(current, 'direct_groups'))
        old = compare(arm(prior, 'full'), arm(prior, 'direct_groups'))
        own = compare(arm(current, 'full'), arm(prior, 'full'))
        s = new.get('ssim_gray_fullframe_v1', {})
        relative = (s['delta'] - old['ssim_gray_fullframe_v1']['delta']) if s.get('n') == len(pages) and old.get('ssim_gray_fullframe_v1',{}).get('n') == len(pages) else None
        complete = all(own.get(k, {}).get('n') == len(pages) for k in ('ssim_gray_fullframe_v1', 'lpips_alex_v01', 'character_multiset_f1')) and s.get('n') == len(pages)
        passed = complete and relative is not None and relative >= -1e-12
        if complete:
            passed &= own['ssim_gray_fullframe_v1']['delta'] >= -1e-12
            passed &= own['lpips_alex_v01']['delta'] <= .003
            passed &= own['character_multiset_f1']['delta'] >= -.003
            if model == 'gpt-5.6-luna':
                passed &= relative >= .003
        generated_new=compare(arm(current,'generated'),arm(current,'direct_groups'))
        generated_old=compare(arm(prior,'generated'),arm(prior,'direct_groups'))
        generated_own=compare(arm(current,'generated'),arm(prior,'generated'))
        gs=generated_new.get('ssim_gray_fullframe_v1',{})
        gr=(gs['delta']-generated_old['ssim_gray_fullframe_v1']['delta']) if gs.get('n') == len(pages) and generated_old.get('ssim_gray_fullframe_v1',{}).get('n') == len(pages) else None
        passed &= gs.get('n')==len(pages) and gr is not None and gr>=-1e-12
        passed &= generated_own.get('ssim_gray_fullframe_v1',{}).get('delta',-1)>=-1e-12
        result.append(dict(model=model, generated_vs_direct=generated_new, generated_relative_ssim_change=gr, generated_own_vs_prior=generated_own, full_vs_direct=new, prior_full_vs_direct=old, own_vs_prior=own,
                           relative_ssim_change=relative, passes=bool(passed)))
    expand = success and all(r['passes'] for r in result)
    out = run/'PILOT_SELECTION.json'; assert not out.exists()
    save(out, dict(expand_same20=expand, all45_rendered=success, pages=pages, by_model=result,
                   interpretation='Development gate only. No held-out claim; no per-model/page mixture. A failed pilot is retained and not expanded.',
                   bindings={str(f): sha(f) for f in (run/'DEVELOPMENT_PLAN.json', summary, baseline, Path(__file__).resolve())}))
    print(dict(expand_same20=expand, all45_rendered=success, models=[(r['model'],r['relative_ssim_change'],r['passes']) for r in result]))


if __name__ == '__main__':
    import sys
    select(*(Path(p).resolve() for p in sys.argv[1:]))
