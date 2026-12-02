"""Offline fourteen metrics for an explicit manifest, independent of quality gates."""
import json
import math
import socket
from pathlib import Path
import numpy as np
import hashlib
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()


def save(path, value):
    with Path(path).open('x') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def run(manifest, dest):
    dest=Path(dest);dest.mkdir(exist_ok=False);cache=dest/'ocr';cache.mkdir()
    data=read(manifest);rows=data['rows'];sources=read(data['sources'])
    protocol=ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json'
    weights=read(protocol)
    bindings=read(ROOT/'outputs/uniform-viewport20-3model-20261103/PROTOCOL.json')['metric_weight_bindings']
    assert all(sha(p)==h for p,h in bindings.items())
    inputs=[Path(__file__),Path(manifest),Path(data['sources']),protocol,
        ROOT/'src/uniui/fullpage_metrics.py',ROOT/'src/uniui/element_metrics.py',
        ROOT/'research/run_blind_eval_twenty.py',ROOT/'.local/evaluation-vision-ocr-v1']
    for row in rows:
        inputs.append(Path(sources[row['page']]['receipt']['reference']))
        if row.get('render_folder'):
            folder=Path(row['render_folder']);render=read(folder/'render/GeneratedScreen.json')
            assert render['typechecked'] and not render['pageErrors']
            inputs.extend([folder/'render/GeneratedScreen.json',folder/'render/GeneratedScreen.png'])
    frozen={str(p):sha(p) for p in inputs}
    save(dest/'PROTOCOL.json',{'created':now(),'inputs':frozen,'weights':bindings,
        'new_api_calls':0,'new_renders':0,'all_available_outputs_included':True,
        'invalid_OCR_boxes_preserved_and_five_dependent_metrics_null':True,'quality_and_conformance_separate':True,'no_resize_alignment_crop_or_mask':True,
        'historical_results_unchanged':True,'no_cross_model_aggregation':True})
    def deny(*args,**kwargs):raise RuntimeError('EVALUATION_NETWORK_FORBIDDEN')
    socket.create_connection=deny;socket.socket.connect=deny
    import torch,lpips
    from pytorch_msssim import ms_ssim
    from skimage.color import rgb2lab,deltaE_ciede2000
    from uniui.fullpage_metrics import load_srgb,fullframe_ssim,require_same_canvas
    from uniui.element_metrics import text_diagnostics
    from run_blind_eval_twenty import recognize
    torch.set_num_threads(4);torch.hub.set_dir(weights['torch_hub'])
    net=lpips.LPIPS(net='alex',version='0.1',pretrained=True,pnet_rand=False,
        model_path=weights['weights']['linear_weights'],verbose=False).float().eval()
    tensor=lambda a:torch.from_numpy(np.array(a)).permute(2,0,1).unsqueeze(0).float()/255
    sanity={};checks=0
    for row in rows:
        row.update(metrics=None,measurement_status='unavailable_no_render')
        if not row.get('render_folder'):continue
        source=sources[row['page']]['receipt'];shot=Path(row['render_folder'])/'render/GeneratedScreen.png'
        a,_=load_srgb(Path(source['reference']),assume_untagged_srgb=True)
        b,_=load_srgb(shot,assume_untagged_srgb=True);require_same_canvas(a,b)
        assert list(a.size)==source['canvas'] and sha(source['reference'])==source['reference_sha256']
        aa=np.asarray(a,dtype=np.float64)/255;bb=np.asarray(b,dtype=np.float64)/255
        ta,tb=tensor(a),tensor(b);de=deltaE_ciede2000(rgb2lab(aa),rgb2lab(bb));mse=float(np.mean((aa-bb)**2))
        ref,rb=recognize(Path(source['reference']),cache,ROOT/'.local/evaluation-vision-ocr-v1')
        pred,pb=recognize(shot,cache,ROOT/'.local/evaluation-vision-ocr-v1')
        try:
            text=text_diagnostics(ref['observations'],pred['observations'],list(a.size))
        except ValueError as exc:
            # Preserve raw OCR and original validation bounds. A detector error
            # makes its five dependent metrics unavailable, not the screenshot.
            text={'metrics':{k:None for k in ('character_multiset_f1','exact_line_occurrence_f1',
                'soft_line_text_f1','text_box_iou_coverage','matched_center_distance_diagonal')},
                'measurement_error':str(exc),'raw_ocr_unchanged':True,'boxes_clamped':False} 
        scores={**fullframe_ssim(a,b),**text['metrics']}
        with torch.inference_mode():
            scores.update(lpips_alex_v01=float(net(ta*2-1,tb*2-1,normalize=False).item()),
                ms_ssim_rgb=float(ms_ssim(ta,tb,size_average=True,**weights['ms_ssim']).item()))
            if not sanity:
                sanity={'lpips_self':float(net(ta*2-1,ta*2-1,normalize=False).item()),
                    'ms_ssim_self':float(ms_ssim(ta,ta,size_average=True,**weights['ms_ssim']).item())}
                assert sanity['lpips_self']<1e-7 and abs(sanity['ms_ssim_self']-1)<1e-6
        scores.update(mae_rgb_01=float(abs(aa-bb).mean()),rmse_rgb_01=math.sqrt(mse),
            psnr_rgb_db=-10*math.log10(mse) if mse else '+Infinity',
            deltaE2000_pixel_mean=float(de.mean()),deltaE2000_pixel_p95=float(np.quantile(de,.95,method='linear')))
        diff=np.asarray(a,dtype=np.int32)-np.asarray(b,dtype=np.int32)
        assert abs(scores['mae_rgb_01']-float(np.abs(diff).sum())/(diff.size*255))<1e-12
        assert abs(scores['rmse_rgb_01']-math.sqrt(float(np.square(diff,dtype=np.int64).sum())/diff.size)/255)<1e-12
        assert set(scores)==set(weights['metrics']) and len(scores)==14;checks+=2
        row.update(measurement_status='evaluated_partial_ocr_unavailable' if 'measurement_error' in text else 'evaluated',metrics=scores,image_sha256=sha(shot),
            ocr_bindings=[rb,pb],text_diagnostics=text)
        print(row['model'],row['page'],row.get('arm',row.get('case')),'metric values',sum(v is not None for v in scores.values()),'of14',flush=True)
    assert all(sha(p)==h for p,h in frozen.items())
    result={'rows':rows,'sanity':sanity,'independent_pixel_arithmetic_checks':checks,
        'evaluated':sum(r['metrics'] is not None for r in rows),'planned_rows':len(rows),
        'new_api_calls':0,'no_composite_score':True,'model_pooling':False}
    save(dest/'RESULTS.json',result)
    return result


if __name__=='__main__':
    import sys
    run(*sys.argv[1:])
