"""Summarize the two requested within-model studies; no model calls."""
from pathlib import Path
import json
from collections import Counter
from viewport_v4.common import ROOT,read,sha,now
from .paper_feedback54_audit_v2 import KEYS

SUITE=ROOT/'outputs/viewport-v8-repair-ablation-20261105/model-extension59-20261107'
MODELS=('gpt-5.6-luna','gpt-6.1-terra')

def run():
    reports=[];summary={};inputs={}
    for model in MODELS:
        n=SUITE/model;a=read(n/'AUDIT_REPORT.json');rows=read(n/'ALL_100_CELLS.json')
        assert a['model']==model and len(rows)==100
        inputs[str(n/'AUDIT_REPORT.json')]=sha(n/'AUDIT_REPORT.json')
        inputs[str(n/'ALL_100_CELLS.json')]=sha(n/'ALL_100_CELLS.json')
        counts={}
        for pair in a['pairs']:
            c=Counter()
            for v in pair['metrics'].values():
                if not v['n']:c['unavailable']+=1;continue
                x=v['full_minus_other']*(-1 if v['direction']=='lower' else 1)
                c['equal' if abs(x)<1e-12 else 'better' if x>0 else 'worse']+=1
            counts[pair['other_arm']]=dict(c)
        failures=[]
        for r in rows:
            if r['arm'] not in ('full','direct_rn') or r['status']=='success':continue
            log=n/r['arm']/('page-'+r['page'])/'evaluation/render.log'
            errors=[s for s in log.read_text().splitlines() if 'error TS' in s] if log.exists() else []
            failures.append(dict(page=r['page'],arm=r['arm'],status=r['status'],error=r.get('error'),typecheck_errors=errors))
        missing=[dict(page=r['page'],arm=r['arm'],metrics=[k for k,v in r['metrics'].items() if v is None],
                      reason=r.get('text_diagnostics',{}).get('measurement_error'))
                 for r in rows if r['status']=='success' and any(v is None for v in r['metrics'].values())]
        summary[model]=dict(arms=a['arms'],pairs=a['pairs'],metric_direction_counts=counts,failures=failures,
                            unavailable_metrics=missing,ledger=a['ledger'])
        reports += [model+' (low)','', '|条件|首次可评测/20|最终可评测/20|失败|未跑|','|---|---:|---:|---:|---:|']
        for arm in ('full','raw','direct_rn'):
            v=a['arms'][arm];reports.append(f"|{arm}|{v['first_success'] if v['first_success'] is not None else '不适用'}|{v['success']}|{v['failed']}|{v['not_run']}|")
        reports+=['','|比较臂|共同n|SSIM 完整/比较 ↑|LPIPS 完整/比较 ↓|Text IoU 完整/比较 ↑|中心误差 完整/比较 ↓|','|---|---:|---:|---:|---:|---:|']
        for pair in a['pairs']:
            vals=[]
            for key in KEYS:
                v=pair['metrics'][key];vals.append(f"{v['full_mean']:.6f}/{v['other_mean']:.6f} (n={v['n']})" if v['n'] else 'null')
            reports.append('|'+pair['other_arm']+'|'+str(pair['common_n'])+'|'+'|'.join(vals)+'|')
        reports+=['','14指标方向统计（不构成综合分）：'+json.dumps(counts,ensure_ascii=False),'',
            '失败定位：'+json.dumps(failures,ensure_ascii=False),'',
            '测量缺失（原始OCR保留，不裁框/补分，逐指标有效n单列）：'+json.dumps(missing,ensure_ascii=False),'',
            '各自成功集合均值、逐指标共同名单和负向结果见该模型AUDIT_REPORT.json；全100行见ALL_100_CELLS.json。','']
        reports+=['各臂各自成功集合均值（集合可能不同，不直接作为配对优势证据）：','',
                  '|指标|full 均值(n)|raw 均值(n)|direct RN 均值(n)|','|---|---:|---:|---:|']
        for key in a['arms']['full']['means']:
            values=[]
            for arm in ('full','raw','direct_rn'):
                entry=a['arms'][arm]['means'][key]
                values.append(f"{entry['mean']:.6f} ({entry['n']})" if entry['n'] else 'null (0)')
            reports.append('|'+key+'|'+'|'.join(values)+'|')
        reports+=['']
    lines=['固定20页：追加两模型的同模型对照与消融','',
           '每个模型分别比较完整流程、原始DSL直接编译、直接RN。单模块消融为补充，不按结果挑选模型或截图。',
           '原始DSL与两种单模块消融复用同一份生成输出，不是独立重新生成。首次统计不含结构纠错，但传输重试另计。','']+reports+[
           '解释范围：固定20页参与过开发、每条件单次生成；完整流程和直接RN请求/纠错预算不同。不能作跨模型排名、等预算比较、独立留出验证或孤立DSL因果结论。',
           '类型检查失败不等于排版无法评测的内在结论：包括图标名、重复样式键等工程错误。本协议保持原类型检查，未对对照输出临时修代码；失败分数null。',
           '所有可渲染输出均评分，包括边界/位置诊断未通过的输出；文字框指标不覆盖全部组件。GUIGroup为借用上游。',
           '本轮仅变更指定模型，保持Terra58的producer14、feedback_v6、20名单、输入、提示及指标。旧GLM/DeepSeek producer9结果不合并。',
           '原实验协议、账本与分数保持。此次不继承历史503特批；所有非连接提供方错误立即停止。','']
    for name,data in [('SUMMARY.json',dict(created=now(),models=summary,inputs=inputs,no_model_pooling=True,no_composite_score=True))]:
        with (SUITE/name).open('x') as f:json.dump(data,f,ensure_ascii=False,indent=2)
    with (SUITE/'REPORT.md').open('x') as f:f.write('\n'.join(lines))
    assert all(sha(p)==h for p,h in inputs.items())
    print('Both model reports saved; no API calls.')

if __name__=='__main__':run()
