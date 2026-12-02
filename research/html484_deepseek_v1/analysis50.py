"""All14 metrics and multiplicity-aware, paired inference on the completed50."""
import html,json,math
from datetime import datetime,timezone
import numpy as np
from paper_pipeline_html_v1.generation_summary import LOWER
from .common import OUT,OLD,read,save,sha

LABELS={'ssim_gray_fullframe_v1':'灰度 SSIM ↑','ssim_rgb_fullframe_v1':'RGB SSIM ↑','ms_ssim_rgb':'MS-SSIM ↑',
'lpips_alex_v01':'LPIPS ↓','mae_rgb_01':'MAE ↓','rmse_rgb_01':'RMSE ↓','psnr_rgb_db':'PSNR ↑',
'deltaE2000_pixel_mean':'平均色差 ΔE ↓','deltaE2000_pixel_p95':'95%分位色差 ↓','character_multiset_f1':'字符 F1 ↑',
'exact_line_occurrence_f1':'精确文本行 F1 ↑','soft_line_text_f1':'软匹配文本行 F1 ↑','text_box_iou_coverage':'文字框 IoU ↑',
'matched_center_distance_diagonal':'文字中心位置误差 ↓'}
ARMS={'image_only':'纯图片 Direct','raw_perception':'原始 OCR/UIED Direct','raw_perception_budget':'原始识别＋反馈',
      'no_visual_feedback':'去视觉反馈','full':'完整流程'}


def holm(values):
    keys=sorted(values,key=values.get);out={};prior=0
    for i,k in enumerate(keys):prior=max(prior,min(1.,values[k]*(len(keys)-i)));out[k]=prior
    return out


def main():
    OUT.mkdir(exist_ok=True);s=read(OLD/'report/CURRENT.json');rows=s['rows'];stats={}
    for arm in [a for a in ARMS if a!='full']:
        left={r['page']:r for r in rows if r['arm']=='full'};right={r['page']:r for r in rows if r['arm']==arm}
        pairs=s['arms'][arm]['full_minus_arm'];tests={}
        for metric in LABELS:
            pages=pairs[metric]['pages'];delta=np.array([left[p]['metrics'][metric]-right[p]['metrics'][metric] for p in pages])
            rng=np.random.default_rng(20261111);extreme=0;repetitions=100000;observed=abs(delta.mean())
            for _ in range(100):
                signs=rng.integers(0,2,(1000,len(delta)),dtype=np.int8)*2-1
                extreme+=int(np.sum(abs((signs*delta).mean(axis=1))>=observed-1e-14))
            tests[metric]=(extreme+1)/(repetitions+1)
        adjusted=holm(tests)
        stats[arm]={m:dict(pairs[m],paired_sign_flip_p=tests[m],holm_p_within14=adjusted[m],monte_carlo_samples=100000) for m in LABELS}
    budget=stats['raw_perception_budget'];visual=[m for m in LABELS if m not in ['character_multiset_f1','exact_line_occurrence_f1','soft_line_text_f1','text_box_iou_coverage','matched_center_distance_diagonal']]
    assert len(visual)==9
    gate=all(budget[m]['delta']*(-1 if m in LOWER else 1)>0 and budget[m]['holm_p_within14']<.05 for m in ['ssim_gray_fullframe_v1','lpips_alex_v01','ms_ssim_rgb'])
    gate &= s['arms']['full']['success']==50
    result=dict(status='expansion_supported' if gate else 'review_required',created_utc=datetime.now(timezone.utc).isoformat(),new_api_calls=0,
        source_report=str(OLD/'report/CURRENT.json'),source_sha256=sha(OLD/'report/CURRENT.json'),arms={a:s['arms'][a] for a in ARMS},paired=stats,
        visual_metrics_direction_improved=sum(budget[m]['delta']*(-1 if m in LOWER else 1)>0 for m in visual),
        visual_metrics_holm_significant=sum(budget[m]['holm_p_within14']<.05 for m in visual),
        decision_basis='Completed development50 supports a frozen full-dataset characterization: positive SSIM,LPIPS,MS-SSIM after Holm14 and50/50 HTML rendering. This gate is selected after the development run, not a preregistered confirmatory claim.',
        no_universal_superiority_claim=True,text_caveat='Against raw+feedback, character/line F1 and text-box IoU means are lower; their paired intervals include zero. Keep all14 metrics.',
        next_scope='All484 original numeric IDs with DeepSeek only. Inherit frozen50 outputs with explicit provenance, generate remaining434 under identical HTML prompts/compiler/feedback. Version only transport classification and failure accounting. HTML only; RN belongs to Mobile and is not an expansion gate.',
        old_failures_preserved=True,no_model_or_page_best_of=True)
    target=OUT/'ANALYSIS50.json'
    if not target.exists():save(target,result)
    else:result=read(target)
    header='<tr><th>指标</th>'+''.join('<th>'+v+'</th>' for v in ARMS.values())+'</tr>'
    table='<tr><td>HTML成功数</td>'+''.join(f'<td>{s["arms"][a]["success"]}/50</td>' for a in ARMS)+'</tr>'
    for m,label in LABELS.items():table+='<tr><td>'+label+'</td>'+''.join(f'<td>{s["arms"][a]["means"][m]:.4f}</td>' for a in ARMS)+'</tr>'
    paired='<tr><th>指标</th><th>完整−原始识别＋反馈</th><th>95%配对区间</th><th>Holm14 p</th><th>胜/负/平</th></tr>'
    for m,label in LABELS.items():
        x=budget[m];paired+=f'<tr><td>{label}</td><td>{x["delta"]:+.6f}</td><td>{x["paired_bootstrap_95"][0]:+.6f}, {x["paired_bootstrap_95"][1]:+.6f}</td><td>{x["holm_p_within14"]:.6f}</td><td>{x["wins"]}/{x["losses"]}/{x["ties"]}</td></tr>'
    (OUT/'analysis50.html').write_text('<!doctype html><meta charset="utf-8"><title>DeepSeek50 全14指标</title><style>body{font:15px system-ui;margin:28px;color:#172335}table{border-collapse:collapse;margin:20px 0;font-variant-numeric:tabular-nums}td,th{border:1px solid #ccd3dc;padding:9px;text-align:right}td:first-child,th:first-child{text-align:left}p{max-width:1100px;line-height:1.7}</style><h1>DeepSeek 前50张 · 全14指标</h1><p>各列均值按该组成功样本计算；成功率保留全部50张。下方配对比较只用共同成功的48张。没有复合总分，不混合模型。前50张是开发样本，不称为独立未见测试集。</p><table>'+header+table+'</table><p>9项视觉指标均值更优；文本指标没有一致优势。统计采用100000次配对符号翻转，各对照内14指标做Holm校正，配对bootstrap区间为95%未校正描述区间。</p><table>'+paired+'</table><p>原始失败、政策拒绝及未知费用全部保留。RN原检查45/50，与HTML成功率分开报告。<a href="ANALYSIS50.json">完整JSON与扩展决定</a></p>')
    print(json.dumps({k:result[k] for k in ['status','visual_metrics_direction_improved','visual_metrics_holm_significant']}))


if __name__=='__main__':main()
