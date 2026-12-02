"""Offline 14-metric evaluation, only the prebound application content canvas."""
import json
import math
from pathlib import Path
import socket
import numpy as np
from PIL import Image
from app_content_v1.content import save,sha
from viewport_v2.run import OUT,ROOT,MODELS,read,check_bindings


def main():
    check_bindings()
    dest=OUT/'evaluation';dest.mkdir(exist_ok=False)
    weights=read(ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json')
    bindings=read(OUT/'PROTOCOL.json')['metric_weight_bindings']
    for p,h in bindings.items():
        if sha(p)!=h:raise RuntimeError('WEIGHT_DRIFT')
    def deny(*a,**kw):raise RuntimeError('EVALUATION_NETWORK_FORBIDDEN')
    socket.create_connection=deny;socket.socket.connect=deny
    import torch,lpips
    from pytorch_msssim import ms_ssim
    from skimage.color import rgb2lab,deltaE_ciede2000
    from uniui.fullpage_metrics import load_srgb,fullframe_ssim,require_same_canvas
    from uniui.element_metrics import text_diagnostics
    from run_blind_eval_twenty import recognize
    torch.set_num_threads(4);torch.hub.set_dir(weights['torch_hub'])
    net=lpips.LPIPS(net='alex',version='0.1',pretrained=True,pnet_rand=False,model_path=weights['weights']['linear_weights'],verbose=False).float().eval()
    tensor=lambda a:torch.from_numpy(np.array(a)).permute(2,0,1).unsqueeze(0).float()/255
    cache=dest/'ocr';cache.mkdir();rows=[];arithmetic_checks=0;sanity={}
    mapping={v['page']:v['receipt'] for v in read(OUT/'INPUT_MAPPING.json').values()}
    for model in MODELS:
        for page,r in mapping.items():
            out=OUT/model/f'page-{page}';shot=out/'render/GeneratedScreen.png'
            row={'model':model,'page':page,'source':r['reference'],'source_sha256':r['reference_sha256'],'endpoint':None,'metrics':None,'status':'unavailable'}
            if shot.exists() and read(out/'RENDER.json')['exit_code']==0:
                a,_=load_srgb(Path(r['reference']),assume_untagged_srgb=True);b,_=load_srgb(shot,assume_untagged_srgb=True)
                require_same_canvas(a,b)
                if list(a.size)!=r['canvas'] or sha(r['reference'])!=r['reference_sha256']:raise RuntimeError('CONTENT_CANVAS_DRIFT')
                aa=np.asarray(a,dtype=np.float64)/255;bb=np.asarray(b,dtype=np.float64)/255
                ta,tb=tensor(a),tensor(b);lab_a,lab_b=rgb2lab(aa),rgb2lab(bb)
                de=deltaE_ciede2000(lab_a,lab_b);mse=float(np.mean((aa-bb)**2))
                ref,rb=recognize(Path(r['reference']),cache,ROOT/'.local/evaluation-vision-ocr-v1')
                pred,pb=recognize(shot,cache,ROOT/'.local/evaluation-vision-ocr-v1')
                text=text_diagnostics(ref['observations'],pred['observations'],list(a.size));scores={**fullframe_ssim(a,b),**text['metrics']}
                with torch.inference_mode():
                    scores.update(lpips_alex_v01=float(net(ta*2-1,tb*2-1,normalize=False).item()),ms_ssim_rgb=float(ms_ssim(ta,tb,size_average=True,**weights['ms_ssim']).item()))
                    if not sanity:
                        sanity={'lpips_self':float(net(ta*2-1,ta*2-1,normalize=False).item()),'ms_ssim_self':float(ms_ssim(ta,ta,size_average=True,**weights['ms_ssim']).item())}
                        assert sanity['lpips_self']<1e-7 and abs(sanity['ms_ssim_self']-1)<1e-6
                scores.update(mae_rgb_01=float(abs(aa-bb).mean()),rmse_rgb_01=math.sqrt(mse),psnr_rgb_db=-10*math.log10(mse) if mse else '+Infinity',deltaE2000_pixel_mean=float(de.mean()),deltaE2000_pixel_p95=float(np.quantile(de,.95,method='linear')))
                # Independently derive integer-channel errors, avoiding reuse of the
                # normalized subtraction above and checking content-only domain size.
                diff=np.asarray(a,dtype=np.int32)-np.asarray(b,dtype=np.int32)
                assert abs(scores['mae_rgb_01']-float(np.abs(diff).sum())/(diff.size*255))<1e-12
                assert abs(scores['rmse_rgb_01']-math.sqrt(float(np.square(diff,dtype=np.int64).sum())/diff.size)/255)<1e-12
                assert len(scores)==14;arithmetic_checks+=2
                row.update(status='evaluated',endpoint=str(shot),endpoint_sha256=sha(shot),canvas=list(a.size),metrics=scores,ocr_bindings=[rb,pb],text_diagnostics=text)
            rows.append(row)
    means={}
    for model in MODELS:
        good=[r for r in rows if r['model']==model and r['metrics']]
        means[model]={'planned':2,'evaluated':len(good),'metrics':{k:{'mean':float(np.mean([r['metrics'][k] for r in good if isinstance(r['metrics'][k],(float,int))])) if any(isinstance(r['metrics'][k],(float,int)) for r in good) else None,'n':sum(isinstance(r['metrics'][k],(float,int)) for r in good)} for k in good[0]['metrics']} if good else {}}
    save(dest/'RESULTS.json',{'domain':'prebound uniform screenshot viewport; no post-generation crop, mask, alignment or resize','rows':rows,'models':means,'sanity':sanity,'independent_pixel_arithmetic_checks':arithmetic_checks,'weight_bindings':bindings,'old_scores_reused':False,'limitations':'2 historical development pages, not held-out evidence, no Direct comparison and no causal DSL claim. OCR errors remain; pixel DeltaE is not isolated text color truth.'})
    print(json.dumps({'evaluated':sum(r['metrics'] is not None for r in rows),'planned':4,'metrics_per_available_page':14}))

if __name__=='__main__':main()
