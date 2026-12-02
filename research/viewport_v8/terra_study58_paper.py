"""Paper-facing presentation of audited Terra58, without new experiments."""
import json
from collections import Counter
from .terra_study58_recovery503 import N, verify
from .paper_feedback54_audit_v2 import KEYS
from viewport_v4.common import read


def write(name, text):
    with (N/name).open('x') as f:f.write(text)


def run():
    verify();audit=read(N/'AUDIT_REPORT.json');rows=read(N/'ALL_100_CELLS.json')
    counts={}
    for p in audit['pairs']:
        c=Counter()
        for v in p['metrics'].values():
            delta=v['full_minus_other']*(-1 if v['direction']=='lower' else 1)
            c['tie' if abs(delta)<1e-12 else 'better' if delta>0 else 'worse']+=1
        counts[p['other_arm']]=dict(c)
    conformance={a:{field:dict(Counter(str(r.get(field)) for r in rows if r['arm']==a))
        for field in ('geometry_pass','anchor_pass')} for a in audit['arms']}
    write('PAPER_FINDINGS.json',json.dumps(dict(metric_direction_counts=counts,
        conformance_diagnostics=conformance,no_composite_score=True),ensure_ascii=False,indent=2)+'\n')
    text='''Terra58 固定20页同模型比较：论文表述建议

完整流程首次可评测16/20（80%），最终20/20（100%）；直接RN首次及最终均16/20（80%）。首次按逻辑输出统计，传输恢复另列。三种确定性处理消融均20/20可评测，复用同一份生成DSL，不另发生成请求。

在双方共同可评测的16页上，完整流程相对直接RN的SSIM为0.711306 vs 0.671650，LPIPS为0.217789 vs 0.263489，文字框IoU覆盖为0.437195 vs 0.375547，归一化匹配文字中心误差为0.010362 vs 0.014757。四项主要重建与文字位置指标更好；14项均值中12项更好，但字符多重集F1和软行文本F1更差。不能写成所有内容或所有指标都更准确。

各自成功集合的均值应另列：完整流程n=20，直接RN n=16，不把两个不同集合的均值当作配对效果。全部指标及每项n见AUDIT_REPORT.json；论文主比较用共同16页。

消融在同一20页上比较：相对移除方向适配，完整流程8项更好、6项更差；相对移除反馈，12项更好、2项更差（软行文本F1、文字框IoU）；相对同时移除两者，13项更好、1项更差（软行文本F1）。数值差异较小，不能声称每个模块均带来一致或显著收益。这是生成后确定性处理消融，不是生成阶段的独立因果实验。

具体失败/纠错环节：
- 直接RN169：StyleSheet.absoluteFillObject不被当前目标环境类型定义支持。
- 直接RN380：动态百分比宽度被推断为普通string，且引用未定义样式g04。
- 直接RN267：引用未定义height变量。
- 直接RN354：引用未定义newcomer和filterText样式。
这四页未通过预设TypeScript检查，未取得可纳入本协议的截图；不是因视觉分数低而删除，也不等于证明这些代码在所有环境下都完全不能运行。
- 完整流程327/272/11：首次输出使用原schema禁止的负边距。
- 完整流程21：首次输出使用schema未声明的borderLeftWidth（值为0）。
上述四页各用一次结构纠错后通过。这些是明确的输出—DSL契约不匹配，不应笼统描述为模型没有能力生成UI；21页尤其不是由已观察到的排版错误触发。未扩大schema、删除内容或重选高分输出。

局部几何诊断：完整流程8/20通过、源锚点诊断10/20通过；直接RN在16份可评测输出中分别3/16、2/16通过。所有未通过诊断但可渲染的页面仍完整评分。文字位置指标不覆盖所有非文字组件。抽看327页发现完整流程简介换行偏多、底部遮挡；这是一页的观察，不代表逐图人工验收，也未据此改稿重跑。

请求审计：共115次物理请求（full95/direct20），113完成、2失败、0在途，cap135未增。失败为原HTTP503及一次无HTTP状态APIConnectionError；503仅按明确授权原样恢复一次，连接错误按原规则恢复。两次失败的服务端结果、usage及金额未知；113次完成响应已知total_tokens合计2108532，不能将未知失败费用记作0。全部完成响应模型均为gpt-5.6-terra。

适用范围：固定20页参与过开发，每条件仅一份生成；full与direct请求数、分解方式及纠错预算不同，不是等预算比较，也不能孤立归因于DSL。GUIGroup为借用上游。本轮Terra使用producer14，原GLM/DeepSeek20页使用producer9，保留为不同版本的同模型比较，不能无说明合并成统一三模型排名。原协议、历史结果、失败原件及账本前缀均保留。

可支持的论文结论：在该20页开发集上，完整流程提高了Terra输出的最终可评测率，并改善共同可评测页面的主要重建与文字位置指标；首次可评测率与直接RN相同，确定性处理的增益较小且并非所有指标一致。尚不能据此保证新样本或所有模型的高首次成功率。
'''
    write('PAPER_INTERPRETATION.txt',text)
    labels={'full':'Full','direct_rn':'Direct RN','minus_orientation':'Without orientation','minus_feedback':'Without feedback','raw':'Without both'}
    tex=[r'% Fixed development set; within Terra only; no equal-budget claim.',r'\begin{tabular}{lrr}',r'\hline',r'Method & First evaluable & Final evaluable \\',r'\hline']
    for a,v in audit['arms'].items():
        first=str(v['first_success'])+'/20' if v['first_success'] is not None else '--'
        tex.append(f"{labels[a]} & {first} & {v['success']}/20 "+r'\\')
    tex += [r'\hline',r'\end{tabular}','',r'% Paired pages only. Values are full / comparison.',
            r'\begin{tabular}{lrrrrr}',r'\hline',r'Comparison & $n$ & SSIM $\uparrow$ & LPIPS $\downarrow$ & Text IoU $\uparrow$ & Center error $\downarrow$ \\',r'\hline']
    for p in audit['pairs']:
        vals=[f"{p['metrics'][k]['full_mean']:.4f}/{p['metrics'][k]['other_mean']:.4f}" for k in KEYS]
        tex.append(labels[p['other_arm']]+' & '+str(p['common_n'])+' & '+' & '.join(vals)+' '+r'\\')
    tex += [r'\hline',r'\end{tabular}','']
    write('PAPER_TABLES.tex','\n'.join(tex))
    print(json.dumps(counts))


if __name__=='__main__':run()
