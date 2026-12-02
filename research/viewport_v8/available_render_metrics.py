"""Offline quality diagnostics for existing renders, regardless of layout gate.

Does not change historical success labels or primary null scores. No generation,
rendering, API credentials, post-alignment, resizing or best-of selection.
"""
import hashlib, json, math, socket
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'outputs/viewport-v8-repair-ablation-20261105'
DEST = OUT / 'available-render-evaluation-15'


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def save(p, value):
    with Path(p).open('x') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def main():
    DEST.mkdir(exist_ok=False); (DEST / 'ocr').mkdir()
    source = read(OUT / 'SOURCES.revision3.json')['177']['receipt']
    rows = []
    for model in ('glm-5.3-flash', 'deepseek-v4.1-flash'):
        n = OUT / ('full-page-development-12-' + model)
        result = read(n / 'page-177/RESULT.json')
        for phase in ('first', 'final'):
            folder = Path(result[phase + '_folder'])
            render = read(folder / 'render/GeneratedScreen.json')
            assert render['typechecked'] and not render['pageErrors']
            rows.append({'model': model, 'page': '177', 'case': 'development12_' + phase,
                         'scope': 'complete page; first means first renderable, not necessarily first response',
                         'first_generation_pipeline': result['first_pipeline_contract'],
                         'generation_status': 'compiled_and_rendered', 'render_folder': str(folder),
                         'layout_geometry_pass': result[phase + '_geometry']['geometry_check_passed'],
                         'primary_historical_status': result['status'], 'primary_scores': None})
        n = OUT / ('ink-stage-development-14-' + model)
        result = read(n / 'RESULT.json')
        row = {'model': model, 'page': '177', 'case': 'development14_hybrid',
               'scope': 'new three-group batch with five preserved groups; never full-page first generation',
               'generation_status': 'compiled_and_rendered' if result['pipeline_valid'] else 'DSL_source_contract_rejected',
               'render_folder': result.get('final_folder'), 'primary_scores': None,
               'primary_historical_status': 'diagnostic_hybrid' if result['pipeline_valid'] else 'pipeline_rejected',
               'layout_geometry_pass': result.get('hybrid_final_geometry', {}).get('geometry_check_passed')}
        rows.append(row)
    protocol_path = ROOT / 'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json'
    weights = read(protocol_path)
    bindings = read(ROOT / 'outputs/uniform-viewport20-3model-20261103/PROTOCOL.json')['metric_weight_bindings']
    for p, h in bindings.items():
        assert sha(p) == h
    inputs = [Path(__file__), protocol_path, OUT / 'SOURCES.revision3.json', ROOT / 'src/uniui/fullpage_metrics.py',
              ROOT / 'src/uniui/element_metrics.py', ROOT / 'research/run_blind_eval_twenty.py',
              ROOT / '.local/evaluation-vision-ocr-v1', Path(source['reference'])]
    for row in rows:
        if row['render_folder']:
            inputs.extend(Path(row['render_folder']) / name for name in ('render/GeneratedScreen.png', 'render/GeneratedScreen.json', 'STRONG_GATE.json'))
    frozen = {str(p): sha(p) for p in inputs}
    save(DEST / 'PROTOCOL.json', {'created': datetime.now(timezone.utc).isoformat(),
         'scope': 'separate diagnostic metrics for all five existing render artifacts in development12/14 plus explicit unrendered GLM cell',
         'unique_source_pages': 1, 'new_api_calls': 0, 'new_renders': 0, 'input_bindings': frozen,
         'weight_bindings': bindings, 'geometry_pass_not_required_for_quality_measurement': True,
         'historical_primary_scores_and_failure_labels_unchanged': True,
         'diagnostic_scores_are_not_generation_success': True,
         'no_cross_model_or_cross_version_aggregation': True,
         'metric_equations': 'same14 functions/formulas as viewport20.metrics; all scores recomputed',
         'domain': 'original375-wide canonical viewport; no crop/mask/alignment/resize',
         'limits': 'pixel metrics include artwork mismatch and large blank regions; report component positions alongside them'})
    def deny(*args, **kwargs):
        raise RuntimeError('EVALUATION_NETWORK_FORBIDDEN')
    socket.create_connection = deny; socket.socket.connect = deny
    import torch, lpips
    from pytorch_msssim import ms_ssim
    from skimage.color import rgb2lab, deltaE_ciede2000
    from uniui.fullpage_metrics import load_srgb, fullframe_ssim, require_same_canvas
    from uniui.element_metrics import text_diagnostics
    from run_blind_eval_twenty import recognize
    torch.set_num_threads(4); torch.hub.set_dir(weights['torch_hub'])
    net = lpips.LPIPS(net='alex', version='0.1', pretrained=True, pnet_rand=False,
                     model_path=weights['weights']['linear_weights'], verbose=False).float().eval()
    tensor = lambda a: torch.from_numpy(np.array(a)).permute(2, 0, 1).unsqueeze(0).float()/255
    a, _ = load_srgb(Path(source['reference']), assume_untagged_srgb=True)
    assert list(a.size) == source['canvas'] and sha(source['reference']) == source['reference_sha256']
    aa = np.asarray(a, dtype=np.float64)/255; ta = tensor(a); lab_a = rgb2lab(aa)
    ref, rb = recognize(Path(source['reference']), DEST / 'ocr', ROOT / '.local/evaluation-vision-ocr-v1')
    with torch.inference_mode():
        sanity = {'lpips_self': float(net(ta*2-1, ta*2-1, normalize=False).item()),
                  'ms_ssim_self': float(ms_ssim(ta, ta, size_average=True, **weights['ms_ssim']).item())}
    assert sanity['lpips_self'] < 1e-7 and abs(sanity['ms_ssim_self']-1) < 1e-6
    for row in rows:
        row.update(quality_metrics=None, measurement_status='unavailable_no_render')
        if not row['render_folder']:
            continue
        shot = Path(row['render_folder']) / 'render/GeneratedScreen.png'
        b, _ = load_srgb(shot, assume_untagged_srgb=True); require_same_canvas(a, b)
        bb = np.asarray(b, dtype=np.float64)/255; tb = tensor(b)
        de = deltaE_ciede2000(lab_a, rgb2lab(bb)); mse = float(np.mean((aa-bb)**2))
        pred, pb = recognize(shot, DEST / 'ocr', ROOT / '.local/evaluation-vision-ocr-v1')
        text = text_diagnostics(ref['observations'], pred['observations'], list(a.size))
        scores = {**fullframe_ssim(a, b), **text['metrics']}
        with torch.inference_mode():
            scores.update(lpips_alex_v01=float(net(ta*2-1, tb*2-1, normalize=False).item()),
                          ms_ssim_rgb=float(ms_ssim(ta, tb, size_average=True, **weights['ms_ssim']).item()))
        scores.update(mae_rgb_01=float(abs(aa-bb).mean()), rmse_rgb_01=math.sqrt(mse),
                      psnr_rgb_db=-10*math.log10(mse) if mse else '+Infinity',
                      deltaE2000_pixel_mean=float(de.mean()), deltaE2000_pixel_p95=float(np.quantile(de, .95, method='linear')))
        diff = np.asarray(a, dtype=np.int32)-np.asarray(b, dtype=np.int32)
        assert abs(scores['mae_rgb_01']-float(np.abs(diff).sum())/(diff.size*255)) < 1e-12
        assert abs(scores['rmse_rgb_01']-math.sqrt(float(np.square(diff, dtype=np.int64).sum())/diff.size)/255) < 1e-12
        assert len(scores) == 14 and set(scores) == set(weights['metrics'])
        row.update(measurement_status='evaluated', quality_metrics=scores, image_sha256=sha(shot),
                   canvas=list(a.size), ocr_bindings=[rb, pb], text_diagnostics=text)
        print(row['model'], row['case'], '14 metrics evaluated; geometry:', row['layout_geometry_pass'], flush=True)
    assert all(sha(p) == h for p, h in frozen.items())
    save(DEST / 'RESULTS.json', {'rows': rows, 'sanity': sanity, 'images_evaluated': 5,
         'unrendered_cells': 1, 'distinct_source_pages': 1, 'arithmetic_checks': 10,
         'new_api_calls': 0, 'old_primary_results_unchanged': True,
         'no_composite_score': True, 'no_generation_success_inferred_from_metrics': True})


if __name__ == '__main__':
    main()
