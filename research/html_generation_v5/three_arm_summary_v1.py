"""Freeze the original20 three-arm descriptive report; no generation or score selection."""
from pathlib import Path
from datetime import datetime,timezone
from statistics import mean
from collections import Counter
from urllib.parse import quote
import html,os
from viewport_v4.common import ROOT,read,save,sha
from paper_pipeline_html_v1.generation_summary import LOWER,compare

OUT=ROOT/'outputs/html20-three-arm-summary-20261110'
RAW=ROOT/'outputs/html20-raw-perception-full20-comparison-20261110'
IMAGE=ROOT/'outputs/html20-image-only-full20-comparison-20261110'
LABELS={'image_only':'纯图片 Direct','raw_perception':'原始 OCR/UIED → HTML','full':'完整流程 V11'}
SHORT={'gpt-5.6-luna':'Luna','glm-5.3-flash':'GLM','deepseek-v4.1-flash':'DeepSeek'}
SSIM='ssim_gray_fullframe_v1'


def main():
    assert not OUT.exists();r=read(RAW/'COMPARISON.json');i=read(IMAGE/'COMPARISON.json')
    audit_file=ROOT/'outputs/html20-v11-review-20261110/complete_AUDIT.json';audit=read(audit_file)
    assert not r['inflight'] and not i['inflight'] and not audit['inflight']
    assert all(sha(f)==h for f,h in r['bindings'].items())
    rows=[x for x in r['rows']+r['comparison_rows'] if x['arm'] in LABELS]
    assert len(rows)==len({(x['model'],x['page'],x['arm']) for x in rows})==180
    models=[]
    for model in [m['model'] for m in r['models']]:
        arms={a:{x['page']:x for x in rows if x['model']==model and x['arm']==a} for a in LABELS}
        assert all(set(rs)==set(r['pages']) for rs in arms.values())
        stats={}
        for a,rs in arms.items():
            good=[x for x in rs.values() if x['render_status']=='rendered']
            assert all(len(x['metrics'])==14 for x in good)
            metrics={k:mean(x['metrics'][k] for x in good) for k in good[0]['metrics']}
            stats[a]=dict(planned=20,success=len(good),success_rate=len(good)/20,statuses=dict(Counter(x['render_status'] for x in rs.values())),metric_n=len(good),metric_means=metrics)
        pairs={name:compare(arms[a],arms[b]) for name,a,b in [('full_vs_image_only','full','image_only'),('full_vs_raw_perception','full','raw_perception'),('raw_perception_vs_image_only','raw_perception','image_only')]}
        for name,table in pairs.items():
            expected=next(m for m in r['models'] if m['model']==model)['comparisons'][name]
            assert table==expected
        budget={}
        for a,report in [('image_only',i),('raw_perception',r)]:budget[a]=next(x for x in report['usage_by_model'] if x['model']==model)
        requests={x['request_id']:x for x in audit['requests'] if x['model']==model and x['arm']=='dsl'}
        full_usage={x['field']:x['value'] for x in audit['usage'] if x['model']==model and x['arm']=='dsl'}
        assert len(requests)==sum(x['count'] for x in audit['terminal_events'] if x['model']==model and x['arm']=='dsl')
        budget['full']=dict(physical_calls=len(requests),input_tokens=full_usage['input_tokens'],output_tokens=full_usage['output_tokens'],billed_cost_usd=None,
            scope='Local DSL synthesis/corrections including inherited output receipts; excludes shared upstream perception/grouping/shallow preparation. Not fresh calls in this turn.')
        models.append(dict(model=model,label=SHORT[model],arms=stats,comparisons=pairs,budget=budget))
    report=dict(created_utc=datetime.now(timezone.utc).isoformat(),status='complete',pages=r['pages'],models=models,rows=rows,
        planned_cells=180,successful_cells=sum(x['render_status']=='rendered' for x in rows),new_api_calls_this_report=0,
        definition='Success means a validated artifact and rendered screenshot, not a visual-fidelity threshold. Means use successful renders; each pairwise difference uses exactly the intersection of successful pages. Failure is never silently replaced or removed from the planned denominator.',
        input_boundary='Image-only: source screenshot. Raw control: source screenshot + all native OCR line values + original UIED text. Organized source evidence belongs to DSL preparation. RetainedV11 full is uniform for all3 models/all20 pages.',
        limitations=['All20 pages were used during development; no held-out evaluation claim.','One logical whole-page generation per new baseline versus grouped multi-stepV11: same per-call ceilings, unequal total inference budget. FullV11 outputs and original protocol are reused, not a newly rerun matched-budget/retry-policy ablation.','Results characterize the complete pipeline/module group, not an isolated causal benefit of DSL representation. Existing curated-evidenceHTML control remains available separately and is not replaced or relabeled.'],
        failures=[dict(model=x['model'],page=x['page'],arm=x['arm'],status=x['render_status'],result_file=x.get('result_file')) for x in rows if x['render_status']!='rendered'],
        shared_upstream_budget_reference=dict(audit=str(audit_file),shared_shallow_calls_recorded=audit['shared_shallow_calls'],scope='This existing audit records10 shared shallow calls; full upstream walltime/cost is not established here. Do not treat local DSL call counts as full end-to-end cost.'),
        bindings={str(f):sha(f) for f in [RAW/'COMPARISON.json',RAW/'ACTUAL_INPUT_AUDIT.json',RAW/'VIEWER_QA.json',IMAGE/'COMPARISON.json',audit_file,Path(__file__).resolve()]})
    OUT.mkdir();save(OUT/'SUMMARY.json',report);write_html(report)
    print('THREE_ARM_SUMMARY_READY',flush=True)


def write_html(report):
    esc=html.escape;fmt=lambda x:f'{x:.4f}';signed=lambda x:f'{x:+.4f}'
    link=lambda f:quote(os.path.relpath(f,OUT),safe='/')
    parts=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>HTML20：三种流程整体收益</title><style>body{font:15px/1.6 system-ui;background:#f5f7fb;color:#202838;margin:32px auto;max-width:1450px;padding:0 24px}h1{font-size:28px}h2{font-size:21px;margin-top:30px}.lead{font-size:17px}.note,small{color:#596477}table{width:100%;border-collapse:collapse;background:white;font-variant-numeric:tabular-nums}th,td{padding:12px;border-bottom:1px solid #dfe4ec;text-align:right}th:first-child,td:first-child{text-align:left}th{background:#eaf0f7}.scroll{overflow:auto}.gain{color:#176440;font-weight:650}.tag{font-size:13px;color:#667285}details{margin:18px 0}summary{cursor:pointer;font-weight:650}a{color:#2358ad}</style>
<h1>HTML20：三种流程的整体收益与成功率</h1><p class="lead">固定原20张 × 三个模型，三种流程共180个结果单元全部完成，179个成功渲染。完整流程统一使用V11，未按模型或页面挑选版本。</p>
<p class="note">表中每格为成功页面的平均SSIM与成功率；成功指通过输出校验并完成渲染。差值按同模型、同页面配对计算。整理后的结构JSON属于DSL生成步骤，不提供给原始OCR/UIED对照。</p>
<div class="scroll"><table id="main"><thead><tr><th>模型</th><th>纯图片 Direct<br>SSIM / 成功率</th><th>原始 OCR/UIED<br>SSIM / 成功率</th><th>完整流程 V11<br>SSIM / 成功率</th><th>完整 − 纯图片</th><th>完整 − 原始识别</th></tr></thead><tbody>''']
    for m in report['models']:
        cells=['<tr><td>'+m['label']+'</td>']
        for a in LABELS:
            s=m['arms'][a];cells.append(f'<td>{fmt(s["metric_means"][SSIM])}<br><small>{s["success"]}/20 · {s["success_rate"]:.0%}</small></td>')
        for name in ['full_vs_image_only','full_vs_raw_perception']:
            s=m['comparisons'][name][SSIM];cells.append(f'<td class="gain">{signed(s["delta"])}<br><small>配对 n={s["n"]} · 胜 {s["wins"]} / 负 {s["losses"]}</small></td>')
        parts.append(''.join(cells)+'</tr>')
    parts.append('''</tbody></table></div><p class="note">DeepSeek纯图片Direct在1215页触及32K输出上限，保留为1个失败。其均值和配对收益基于其余19页：完整流程在这19页的均值为0.8862，因此配对差值为+0.0739；完整流程上方展示的0.8830是全部20页均值。</p>
<p>相对原始识别对照，GLM为20胜0负，DeepSeek为18胜2负，Luna为12胜8负。原始识别结果本身并未稳定提升直接生成：Luna、GLM均值略降，DeepSeek在共同成功的19页上有所提升。</p>
<p class="note">这是开发集上的整体流程比较。两种新对照为单次整页生成，完整流程使用分组及多步调用，总预算不同；保留V11结果也不是按当前重试策略重新跑出的严格单模块消融。不能把上述差值单独归因于DSL表示，或当作留出集结论。</p>''')
    parts.append(f'<p><a href="{link(RAW/"index.html")}">查看20页截图、14项配对指标及旧整理证据强对照</a> · <a href="SUMMARY.json">下载完整JSON记录</a></p>')
    for m in report['models']:
        parts.append(f'<details class="metrics"><summary>{m["label"]}：全部14项指标</summary><div class="scroll"><table><thead><tr><th>指标 / 优化方向</th><th>纯图片均值</th><th>原始识别均值</th><th>完整流程均值</th><th>配对Δ：完整−纯图片</th><th>配对Δ：完整−原始识别</th></tr></thead><tbody>')
        for k in sorted(m['arms']['full']['metric_means']):
            parts.append('<tr><td>'+esc(k)+(' ↓' if k in LOWER else ' ↑')+'</td>'+''.join('<td>'+fmt(m['arms'][a]['metric_means'][k])+'</td>' for a in LABELS)+''.join('<td>'+signed(m['comparisons'][name][k]['delta'])+'</td>' for name in ['full_vs_image_only','full_vs_raw_perception'])+'</tr>')
        parts.append('</tbody></table></div></details>')
    parts.append('<details><summary>实际调用与token记录</summary><p class="note">下表完整流程仅列本地DSL生成/纠错调用，含复用请求；未包括全部上游准备费用。两种Direct的调用包括失败与重试。实际账单金额未知，不据token估算费用。</p><div class="scroll"><table id="budget"><thead><tr><th>模型</th><th>流程</th><th>物理调用</th><th>输入tokens</th><th>输出tokens</th></tr></thead><tbody>')
    for m in report['models']:
        for a in LABELS:
            b=m['budget'][a];parts.append(f'<tr><td>{m["label"]}</td><td>{LABELS[a]}</td><td>{b["physical_calls"]}</td><td>{b["input_tokens"]:,}</td><td>{b["output_tokens"]:,}</td></tr>')
    parts.append('</tbody></table></div></details></html>');(OUT/'index.html').write_text(''.join(parts))
    save(OUT/'BINDINGS.json',{str(f):sha(f) for f in [OUT/'SUMMARY.json',OUT/'index.html',Path(__file__).resolve()]})


if __name__=='__main__':main()
