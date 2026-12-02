"""Complete HTML experiment inventory with explicit execution and claim scope."""
from datetime import datetime,timezone
from pathlib import Path
from itertools import product
import html,json
from viewport_v4.common import ROOT,read,save

PAPER=Path('$STUDY_ROOT/ui2code paper/审稿修改')
OUT=ROOT/'outputs/html20-ablation-suite-20261110'


def main():
    OUT.mkdir(exist_ok=True)
    p=read(ROOT/'outputs/html20-ablation-controls-v2-20261110/PROTOCOL.json')
    rows=[]
    def add(ident,name,inputs,path,feedback,purpose,scope='原20 × 三模型'):
        rows.append(dict(id=ident,name=name,input=inputs,path=path,feedback=feedback,purpose=purpose,scope=scope))
    add('B0','纯图片 Direct','原图','整页 HTML','无','基础能力；已完成输出复用，DeepSeek1215按新规则从32K升64K补完')
    add('B1','纯图片 Direct + 一轮反馈','原图 + 自身HTML/预览','整页 HTML','一轮模型视觉反馈','反馈本身的收益')
    add('B2','原始 OCR/UIED Direct','原图 + 全部原始OCR行与原UIED','整页 HTML','无','识别证据整体收益；不提供整理后的JSON')
    add('B3','原始 OCR/UIED + 一轮反馈','同B2 + 自身HTML/预览','整页 HTML','一轮模型视觉反馈','原始识别证据条件下反馈收益')
    add('B4','纯图片同调用额度对照','同B1','整页 HTML','固定迭代至2N组调用额度','预算曲线；实际tokens/耗时另报，不称实际费用相同')
    add('B5','原始识别同调用额度对照','同B3','整页 HTML','固定迭代至2N组调用额度','预算曲线；不挑选每页最高分稿')
    for g,c,d,f in product([0,1],repeat=4):
        add(f'G{g}C{c}D{d}F{f}',f'分组{g} · 裁剪{c} · DSL{d} · 模型反馈{f}',
            ('显式语义分组/浅层计划' if g else '整页单框/通用浅层计划')+'；'+('含源图细节截图' if c else '只有整图')+'；同源OCR/字体几何测量',
            '可执行局部层次DSL → 编译HTML/RN' if d else '同准备证据 → HTML',
            '一次可用模型纠错槽（结构优先）' if f else '首次结构合格输出，无模型视觉反馈',
            '四因子完整交叉；G是显式分组约束，C是独立的细节图；保留所有结果。D0属整理证据诊断，不替代B2。')
    for g,c in product([0,1],repeat=2):
        add(f'G{g}C{c}FULL',f'分组{g}/裁剪{c} + 全部反馈','对应G/C完整准备输入','可执行DSL → 固定后端','模型反馈 + Mobile固定反馈','整体流程及去G/去C/去G与C；区别生成阶段与后处理收益')
    add('T','模板编译后端消融','同一份最终可执行DSL及相同画布背景数据；不提供图/OCR','MLLM读取DSL → HTML','同一上游最终DSL','T嵌套于D=1；不能捏造独立五因子正交设计')
    add('V','去结构纠错','同一首次生成响应','首次通过才编译；失败保留','不提供结构纠错','离线合同重放，仅衡量纠错恢复作用，不伪称重新采样')
    add('R','预设重复性','固定1492/1963/2818','完整流程与原始识别各3次','同各自协议','补两次重复；单列方差，不把重复页混入20均值','3页 × 三模型 × 三次')
    record=dict(created_utc=datetime.now(timezone.utc).isoformat(),status='running',pages=p['pages'],models=p['models'],matrix=rows,
        length_ladders=p['length_ladders'],transport_attempts_per_tier=3,
        selection='First structurally valid output; invalid visual correction retains its predecessor. No metric selection, no weakened controls. Reused artifacts and new generations labeled separately.',
        metrics=['14既有指标','成功率及首次成功率','按模型配对差/95%bootstrap CI','反馈/生成/后处理阶段对照','真实调用/重试/输入输出与推理token/耗时/未知费用','源图与结果图片审查'],
        external_requirements=[dict(item='人工用户研究/维护任务耗时',status='需真实参与者，不能由HTML自动跑分替代'),dict(item='原生RN视觉保真与交互',status='此轮仅共享DSL及RN编译检查，未运行原生设备'),dict(item='未见数据泛化',status='本20张已反复用于开发，不能充当未见测试集')],
        statistical_limits=['四因子交叉中G还改变单页任务分解及调用量，须结合实际成本解释。','C在G=0时仍提供原先的源图细节截图，但不附功能分组身份；G因子不代表消除所有上游分组计算。','D的严格表示诊断与原始OCR/UIED整体对照分开报告。','模板后端T只在DSL存在时有定义，采用嵌套消融；不宣称完成32格独立五因子因果设计。'])
    save(OUT/'MATRIX.json',record);save(PAPER/'HTML20_完整消融对照矩阵_20261110.json',record)
    e=html.escape
    cells=''.join('<tr>'+''.join('<td>'+e(str(r[k]))+'</td>' for k in ['id','name','input','path','feedback','purpose','scope'])+'</tr>' for r in rows)
    page='''<!doctype html><meta charset="utf-8"><title>HTML20 完整实验表</title><style>body{font:15px/1.6 system-ui;color:#202735;margin:32px}h1{font-size:25px}table{border-collapse:collapse;width:100%}th,td{border:1px solid #dce2eb;padding:10px;text-align:left;vertical-align:top}th{background:#edf3fa;position:sticky;top:0}tbody tr:nth-child(even){background:#f8fafc}.note{max-width:1100px;color:#536175}code{background:#eef;padding:2px}</style><h1>HTML20 完整对照与消融表</h1><p>固定原20张；Luna、GLM、DeepSeek分别统计。执行中，结果表将另存，不覆盖旧冻结结果。</p><p class="note">两种Direct只得到原图或原始OCR/UIED。整理后的优质JSON属于DSL准备；共享整理证据HTML只列为表示诊断。全部保留失败，不选最高分稿。</p><table><thead><tr>'''+''.join('<th>'+x+'</th>' for x in ['编号','实验','输入','执行路径','反馈','回答的问题 / 限制','规模'])+'</tr></thead><tbody>'+cells+'</tbody></table><p>长度增额梯度：'+e(json.dumps(p['length_ladders'],ensure_ascii=False))+'</p><p class="note">输出截断按阶梯重试；连接/超时/限流每档最多3次。硬上下文窗口不能通过输出额度扩大。费用未知项保留为未知。20张属于开发集；人工研究、原生RN视觉测试与未见数据泛化单列未完成。</p>'
    (OUT/'matrix.html').write_text(page)
    print('MATRIX_READY',len(rows),OUT/'matrix.html',flush=True)


if __name__=='__main__':main()
