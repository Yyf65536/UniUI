"""Report complete cohorts and all metrics without selecting winning pages."""
from collections import Counter
from pathlib import Path
import statistics
import numpy as np
from viewport_v4.common import ROOT, read, save

LOWER = {'lpips_alex_v01','mae_rgb_01','rmse_rgb_01','deltaE2000_pixel_mean',
         'deltaE2000_pixel_p95','matched_center_distance_diagonal'}


def compare(left, right):
    paired = sorted(set(left) & set(right), key=int)
    names = sorted({k for table in (left,right) for row in table.values() for k in (row.get('metrics') or {})})
    result = {}
    for metric in names:
        good = [p for p in paired if left[p].get('metrics') and right[p].get('metrics') and
                left[p]['metrics'].get(metric) is not None and right[p]['metrics'].get(metric) is not None]
        if not good: continue
        a = np.array([left[p]['metrics'][metric] for p in good], dtype=float)
        b = np.array([right[p]['metrics'][metric] for p in good], dtype=float)
        d = a-b; direction = -1 if metric in LOWER else 1
        samples = d[np.random.default_rng(20261109).integers(0,len(good),(20000,len(good)))].mean(axis=1)
        result[metric] = dict(pages=good, n=len(good), candidate=float(a.mean()), comparator=float(b.mean()),
             delta=float(d.mean()), wins=int((direction*d>1e-10).sum()), losses=int((direction*d < -1e-10).sum()),
             ties=int((abs(d)<=1e-10).sum()), paired_bootstrap_95=np.quantile(samples,[.025,.975]).tolist())
    return result


def summarize(output, label):
    assert read(output/(label+'_PENDING.json')) == []
    rows = read(output/(label.lower()+'/RESULTS.json'))['rows'] + [item['row'] for item in read(output/(label+'_REUSED.json'))]
    key = lambda r:(r['variant'],r['model'],r['page'],r['arm'])
    assert len(rows)==len({key(r) for r in rows})==189
    table = {key(r):r for r in rows}
    models = sorted({r['model'] for r in rows})
    old_rows = read(ROOT/'outputs/html-paper-v1-source-flow-final-20261109/SUMMARY.json')['rows']
    old_raw = {}
    initial = read(ROOT/'outputs/html-paper-v1-matched-10-dev-20261109/SUMMARY.json')
    for model, cells in initial['cells'].items(): old_raw[model]=cells
    old_raw['deepseek-v4.1-flash']=read(ROOT/'outputs/html-paper-v1-matched-deepseek-32k-10-dev-20261109/SUMMARY.json')['cells']
    models_out = {}
    for model in models:
        groups = {}
        for variant in sorted({r['variant'] for r in rows if r['model']==model}):
            arms = {a:{r['page']:r for r in rows if r['model']==model and r['variant']==variant and r['arm']==a}
                    for a in ('direct_groups','raw','full')}
            groups[variant] = dict(coverage={a:dict(planned=len(rs),statuses=dict(Counter(r['render_status'] for r in rs.values()))) for a,rs in arms.items()},
                 raw_vs_direct=compare(arms['raw'],arms['direct_groups']), full_vs_direct=compare(arms['full'],arms['direct_groups']),
                 full_vs_raw=compare(arms['full'],arms['raw']))
        def subset(v,a):return {r['page']:r for r in rows if r['variant']==v and r['model']==model and r['arm']==a}
        previous_raw = {r['page']:dict(metrics={'ssim_gray_fullframe_v1':r['raw']['ssim']} if r['raw']['status']=='rendered' else None) for r in old_raw[model]}
        previous_full = {r['page']:r for r in old_rows if r['model']==model and r['arm']=='optimized'}
        models_out[model] = dict(versions=groups, raw_v4_vs_v2=compare(subset('validation_v4','raw'),subset('evidence_v2','raw')),
             raw_v4_vs_previous_generation=compare(subset('validation_v4','raw'),previous_raw),
             full_v4_vs_previous_best_pipeline=compare(subset('validation_v4','full'),previous_full))
    audit = read(output/'AUDIT.json')
    report = dict(scope='Fixed ten development screenshots. v3 is a separate three-page Luna probe, not pooled into the matched ten. All failures retained. Repeated development use is not held-out evidence.',
        models=models_out, rows=rows, new_physical_calls=audit['new_physical_calls'], cost_usd=None,
        changes=['Source-only ownership reconciliation before generation (87/g02 and 395/g02).',
                 'Actual HTML font advances plus content envelopes, source surfaces and text starts supplied equally to both arms.',
                 'v3: within-call allocation plan on both arms, separate failed development hypothesis; no plan-to-style rewriting.',
                 'v4: source geometry checked before final local acceptance, unused correction slot receives a preview and coordinate discrepancies. Structural validation remains required. No score-based choice or generated-style patching.'],
        mobile_alignment=dict(shared=['group ownership','shallow/local synthesis','canonical hierarchical DSL','validation/composition','backend compilation','fixed final feedback'],
             departure='v4 expands the existing correction slot from structural errors to source geometry errors when unused. Mobile has not been rerun with that expanded trigger.',
             rn_check='Compilation only, not a React Native render or cross-platform visual validation.',
             paper_ablation='These are implementation variants inside synthesis/validation, not a separate short-table-prompt contribution. v4 raw includes model-mediated preview feedback, so it must NOT be labeled no-feedback. A unified no-feedback ablation must remove both that correction and the final source feedback.',
             baseline_scope='Direct means per-group HTML generation with the same shared shallow plan and source composition; not a whole-page single-call baseline.',
             publication_status='Development candidate only. No claim of an isolated prompt effect, cross-platform runtime equivalence or held-out superiority.'),
        limitations=['Only system/serif/monospace font families are expressible in the current shared DSL.',
                     'Plans may describe correct regions without implementing the offsets; v3 shows this on the product grid.',
                     'Joint full-width and partial-height side-column layout remains unstable.',
                     'Structural correction can exhaust the shared budget before geometry correction is available.',
                     'OCR-derived evidence is imperfect; metrics are reported individually, without a composite score.'])
    save(output/'SUMMARY.json',report)
    for model, data in models_out.items():
        print(model,'v4 full vs direct',data['versions']['validation_v4']['full_vs_direct']['ssim_gray_fullframe_v1'])
        print('new raw vs old raw',data['raw_v4_vs_previous_generation']['ssim_gray_fullframe_v1'])


if __name__ == '__main__':
    import sys
    summarize(Path(sys.argv[1]).resolve(),sys.argv[2])
