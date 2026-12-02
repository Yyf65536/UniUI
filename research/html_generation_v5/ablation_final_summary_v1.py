"""Readable final tables from closed, frozen analyses; no generation or selection."""
from pathlib import Path
from datetime import datetime, timezone
import html
from viewport_v4.common import ROOT, read, save, sha
from .ablation_report_v2 import OUT, label

CORE = ['image_only', 'raw_perception', 'image_only_feedback',
        'raw_perception_feedback', 'image_only_budget', 'raw_perception_budget', 'g1c1_full']
NAMES = {
    'full_vs_image': '完整流程 − 纯图片 Direct',
    'full_vs_raw': '完整流程 − 原始 OCR/UIED Direct',
    'full_vs_image_feedback': '完整流程 − 纯图片加一轮反馈',
    'full_vs_raw_feedback': '完整流程 − 原始识别加一轮反馈',
    'full_vs_image_budget': '完整流程 − 纯图片同调用上限',
    'full_vs_raw_budget': '完整流程 − 原始识别同调用上限',
    'full_vs_curated_html': '完整流程 − 整理证据 HTML',
    'dsl_vs_html_F0': 'DSL − HTML（模型反馈前）',
    'dsl_vs_html_F1': 'DSL − HTML（模型反馈后）',
    'full_vs_no_crop': '完整流程 − 去局部裁剪',
    'full_vs_no_explicit_grouping': '完整流程 − 去显式分组',
    'full_vs_no_group_or_crop': '完整流程 − 去分组和裁剪',
    'template_vs_model_backend': '固定编译器 − 模型 HTML 映射',
    'full_vs_no_structural_repair': '完整流程 − 去结构纠错',
    'D_by_F': '表示方式与模型反馈的交互',
}


def main():
    result = read(OUT/'RESULTS_CURRENT.json')
    stats = read(OUT/'PAIRED_STATISTICS_V2.json')
    accounting = read(OUT/'ARM_CALL_ACCOUNTING.json')
    repeats = read(OUT/'REPEATED_SAMPLING.json')
    assert result['status'] == 'render_metric_table_complete'
    assert not result['inflight'] and repeats['status'] == 'complete'
    assert stats['results_sha256'] == sha(OUT/'RESULTS_CURRENT.json')
    e = html.escape
    f = lambda x: '—' if x is None else f'{x:.4f}'
    parts = ['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>HTML20 最终实验总表</title>',
        '<style>body{font:15px/1.6 system-ui;color:#202735;margin:32px auto;max-width:1450px;padding:0 18px}table{border-collapse:collapse;width:100%;margin:18px 0}td,th{padding:8px;border:1px solid #dce2eb;text-align:right;white-space:nowrap}td:first-child,th:first-child{text-align:left}th{background:#edf2fa}.scroll{overflow-x:auto}.note{background:#f5f7fb;padding:16px}a{color:#2459a9}h2{margin-top:32px}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>',
        '<h1>HTML20 最终实验总表</h1>',
        '<p>固定原20张，三个模型分别统计。所有预定输出均已产生最终状态，所有可用截图的14指标已计算。结构失败保留；未将失败填成零分，也未按每页最佳结果选稿。</p>',
        '<p><a href="index.html">完整消融、14指标及逐页图片</a> · <a href="matrix.html">冻结实验定义</a> · <a href="auxiliary.html">固定预算轨迹与重复采样</a> · <a href="PAIRED_STATISTICS_V2.json">完整配对统计</a> · <a href="ARM_CALL_ACCOUNTING.json">实际调用账本</a></p>',
        '<div class="note">均值只针对成功输出；成功数单独列出。完整流程与一次调用 Direct 的差异包含准备、分组和预算等多个因素，不能解释为 DSL 单独贡献。同调用上限对照具有相同下游调用次数上限和输出扩容规则，实际调用、tokens、美元费用与上游准备成本并不相等。这20张反复用于开发，结论属于探索性结果。</div>',
        '<h2>主要对照：灰度 SSIM ↑（成功数 / 20）</h2><div class="scroll"><table><tr><th>模型</th>'+''.join('<th>'+e(label(a))+'</th>' for a in CORE)+'</tr>']
    models = []
    for model in result['models']:
        arms = model['arms']; name = model['model']
        parts.append('<tr><td>'+e(name)+'</td>'+''.join('<td>'+f(arms[a]['means'].get('ssim_gray_fullframe_v1'))+f" ({arms[a]['success']}/20)</td>" for a in CORE)+'</tr>')
        st = next(s for s in stats['models'] if s['model'] == name)
        models.append(dict(model=name, primary={a: arms[a] for a in CORE}, contrasts=st['contrasts'], failure_sensitivity_bounds=st['failure_sensitivity_bounds']))
    parts.append('</table></div><p>不同成功数的均值不可直接相减作配对收益；下表只比较双方都有结果的相同页面，并报告配对数 n。</p>')
    parts.append('<h2>同调用上限对照：其他指标的配对变化</h2><p>均为完整流程减去对照；SSIM、MS-SSIM和文本框 IoU 越高越好，LPIPS 越低越好。以下为描述性均值，全部14项指标与区间保留在完整表。</p><div class="scroll"><table><tr><th>模型 / 对照</th><th>n</th><th>SSIM Δ ↑</th><th>LPIPS Δ ↓</th><th>MS-SSIM Δ ↑</th><th>文本框 IoU Δ ↑</th></tr>')
    for m in result['models']:
        for a in ['image_only_budget', 'raw_perception_budget']:
            t = m['arms'][a]['fresh_full_minus_arm']
            metric_keys = ['ssim_gray_fullframe_v1', 'lpips_alex_v01', 'ms_ssim_rgb', 'text_box_iou_coverage']
            vals = [m['model']+' / '+label(a), str(t['ssim_gray_fullframe_v1']['n'])]+[f(t[k]['delta']) for k in metric_keys]
            parts.append('<tr>'+''.join('<td>'+e(v)+'</td>' for v in vals)+'</tr>')
    parts.append('</table></div>')
    for model in models:
        parts.append('<h2>'+e(model['model'])+'：预定消融与配对收益</h2><p>差值单位为 SSIM 原值。95%区间为固定种子的配对 bootstrap；p 值为每模型15项对比内 Holm 校正后的精确符号翻转检验。区间和 p 值都保留，包括不显著和负收益。</p><div class="scroll"><table><tr><th>对比</th><th>n</th><th>平均差</th><th>95%区间</th><th>Holm p</th><th>两组成功数</th></tr>')
        arms = next(m['arms'] for m in result['models'] if m['model'] == model['model'])
        for r in model['contrasts']:
            ci = r['ci95']; success = '四阶段交互' if r['name'] == 'D_by_F' else f"{arms[r['left']]['success']}/20 · {arms[r['right']]['success']}/20"
            vals = [NAMES[r['name']], str(r['n']), f(r['mean_delta']), '—' if ci is None else '['+f(ci[0])+', '+f(ci[1])+']', f(r.get('holm_adjusted_p')), success]
            parts.append('<tr>'+''.join('<td>'+e(v)+'</td>' for v in vals)+'</tr>')
        parts.append('</table></div>')
    parts.append('<p><a href="paired-contrasts.pdf">下载配对收益图 PDF</a> · <a href="budget-trajectories.pdf">下载预设小样本预算轨迹 PDF</a></p><img style="width:100%;height:auto" src="paired-contrasts.png" alt="三模型分别展示全部15项预定配对差值及95%区间">')
    parts.append('<h2>预设3页的重复实验</h2><p>每页3次，共9个运行端点，只有3个独立页面。它们单列，未混入原20页均值；不以一次20/20成功推断稳定100%成功。逐页均值、标准差和失败见<a href="auxiliary.html">重复实验明细</a>。</p><table><tr><th>模型</th><th>完整流程渲染成功</th><th>保留失败</th></tr>')
    for model in models:
        selected = [r for r in repeats['summaries'] if r['model'] == model['model'] and r['arm'] == 'full']
        assert len(selected) == 3 and sum(r['planned'] for r in selected) == 9
        success = sum(r['statuses'].get('rendered', 0) for r in selected)
        parts.append('<tr><td>'+e(model['model'])+'</td><td>'+str(success)+'/9</td><td>'+str(9-success)+'</td></tr>')
    parts.append('</table><h2>实际请求与可复核范围</h2><div class="scroll"><table><tr><th>模型</th><th>本轮物理请求</th><th>已知输入 tokens</th><th>已知输出 tokens</th><th>未知用量尝试</th></tr>')
    for r in result['new_call_accounting']:
        vals = [r['model'], r['new_physical_calls'], r['input_tokens'], r['output_tokens'], r['unknown_usage_attempts']]
        parts.append('<tr>'+''.join('<td>'+e(str(v))+'</td>' for v in vals)+'</tr>')
    parts += ['</table></div><p>物理请求按唯一 request ID 去重；重试、输出长度扩容、充值前失败和恢复探针全部计入。各消融共享前序阶段，不能把每一行的累计费用相加。服务商未给出用量的失败保留为未知，不估成零。<a href="ALL_PHYSICAL_ACCOUNTING.json">全历史账本</a>另含此前实验。</p>',
        '<p>自动扩容只在明确输出截断时触发：Luna 16K→32K→64K→128000；GLM 16K→32K→64K；DeepSeek 32K→64K→128K→256K→384K。任务与证据不变，采用首个完整输出；每档暂态错误最多3次物理尝试。模型硬输入上下文上限不能由客户端直接扩大。</p>',
        '<p>共享可执行 DSL 已执行 HTML 编译和 RN 类型检查；本次没有原生设备视觉验证、独立语义层次标注或真人偏好实验。这些未完成部分不能用编译成功替代。</p>']
    save(OUT/'FINAL_TABLE.json', dict(created_utc=datetime.now(timezone.utc).isoformat(), models=models, physical_accounting=result['new_call_accounting'],
        input_bindings={str(OUT/n):sha(OUT/n) for n in ['RESULTS_CURRENT.json','PAIRED_STATISTICS_V2.json','ARM_CALL_ACCOUNTING.json','REPEATED_SAMPLING.json']},
        original20=True, pooled_models=False, heldout=False, failures_included=True))
    (OUT/'final.html').write_text(''.join(parts))
    print('FINAL_TABLE_WRITTEN', len(models), flush=True)


if __name__ == '__main__':
    main()
