"""Compact local entry point to the complete, versioned overnight evidence."""
import html
import os
from pathlib import Path
from urllib.parse import quote
from viewport_v4.common import ROOT, read, save, sha


def build(report_file, destination):
    report = read(report_file)
    assert report['status'] == 'complete_overnight20'
    destination.mkdir(exist_ok=False)
    url = lambda p: quote(os.path.relpath(Path(p).resolve(), destination.resolve()), safe='/')
    fmt = lambda x: f'{x:.5f}' if isinstance(x,(int,float)) else '—'
    names = {'gpt-5.6-luna': 'Luna', 'glm-5.3-flash': 'GLM', 'deepseek-v4.1-flash': 'DeepSeek'}
    def rows(results):
        output = []
        for model, values in results.items():
            s = values['full_vs_direct'].get('ssim_gray_fullframe_v1',{})
            l = values['full_vs_direct'].get('lpips_alex_v01',{})
            cov = values['coverage']
            success = lambda arm: f"{cov[arm]['statuses'].get('rendered', 0)}/{cov[arm]['planned']}"
            output.append('<tr><th>' + names[model] + '</th>' + ''.join('<td>' + text + '</td>' for text in [
                success('full'), success('direct_groups'), str(s.get('n',0)), fmt(s.get('candidate')), fmt(s.get('comparator')),
                f"{s['delta']:+.5f}" if 'delta' in s else '—', ' ～ '.join(fmt(v) for v in s.get('paired_bootstrap_95',[])),
                f"{s.get('wins',0)}/{s.get('losses',0)}/{s.get('ties',0)}", fmt(l.get('candidate')), fmt(l.get('comparator'))]) + '</tr>')
        return ''.join(output)
    heading = '<tr><th>模型</th><th>流程成功</th><th>Direct成功</th><th>配对n</th><th>流程SSIM ↑</th><th>Direct SSIM ↑</th><th>差值</th><th>差值95%区间</th><th>胜/负/平</th><th>流程LPIPS ↓</th><th>Direct LPIPS ↓</th></tr>'
    table = lambda results: '<div class="scroll"><table>' + heading + rows(results) + '</table></div>'
    versions = [('v11', report['frozen_validation']['all20'], '冻结后的新增10张验证单独保留', ROOT/'outputs/html20-v11-acceptance-20261110/index.html', None)]
    versions += [(c['version'], {m: v['all20'] for m, v in c['results'].items()},
                  '全部20张开发回归；' + ('通过预先记录的统一采用规则' if c['selected_by_declared_gate'] else '未通过预先记录的统一采用规则'),
                  Path(c['artifacts']['viewer']['path']), c['new_calls']) for c in report['development_candidates']]
    blocks = []
    for version, results, scope, viewer, calls in versions:
        blocks.append('<details' + (' open' if version == report['latest_candidate'] else '') + '><summary>' + version.upper() + ' · ' + scope + '</summary>' +
                      ('<p>本候选新增真实请求：' + str(calls) + '。缓存的历史请求保留在同条件预算记录中，不重复计费统计。</p>' if calls is not None else '') +
                      table(results) + '<p><a href="' + url(viewer) + '">打开本版逐页截图、阶段对照和全部14项指标</a></p></details>')
    reached = report['goal_all_models_mean_ssim_above_direct']
    pilot=report['font_registry_pilot']
    pilot_block='<h2>字体扩展：三页开发试验</h2><p>固定1492、1963、2818，属于已有20张的子集。'
    pilot_block+=('通过开发标准，已按同一规则扩展到20张；完整结果在上方单独列出。' if pilot['selection']['expand_same20'] else '未通过预先记录的开发标准，没有扩展；其余17张未运行本候选。')
    pilot_block+='两组均重新生成并共享新增字体证据。本表只有3张，不应与20张主表混算。</p>'+table(pilot['results'])+'<p><a href="'+url(pilot['artifacts']['viewer']['path'])+'">打开字体试验逐页对照与全部指标</a></p>'
    frame=report['content_frame_pilot']
    frame_block='<h2>内容框与32K：后续受限试验</h2>'
    if frame['status']=='stopped_wire_preflight':
        frame_block+='<p>GLM32K实际生成预检未通过，保留已发生的调用，未展开三页试验。</p>'
    else:
        frame_block+='<p>仍使用1492、1963、2818。模型显式生成内容框方向、尺寸和边距，固定分组框由宿主管理；再降为原有Mobile层次DSL。Luna/DeepSeek复用完整V17 Direct，GLM两臂都提高到32K并新生成。'
        frame_block+=('通过预先记录的开发标准，已扩展同一20张。' if frame['selection']['expand_same20'] else '未通过预先记录的开发标准，没有扩展。')
        frame_block+='该试验同时改变内容框生成契约和GLM预算，不是单一因素消融；三页分数不与20张主表混算。</p>'+table(frame['results'])+'<p><a href="'+url(frame['artifacts']['viewer']['path'])+'">打开内容框试验逐页对照与全部指标</a></p>'
    outcome = ('统一版本的三个模型均值均高于 Direct；区间与逐页输赢见下表。' if reached else
               '尚未取得三个模型一致优于 Direct 的 SSIM 均值。已完成的负结果和失败记录均保留。')
    page = '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HTML20 夜间优化验收</title><style>
body{font:15px/1.7 system-ui,sans-serif;background:#f6f7fa;color:#252b36;margin:32px;max-width:1550px}h1{font-size:27px}h2{font-size:21px;margin-top:30px}.lead{background:white;border-left:4px solid #476591;padding:18px 22px}p{max-width:1150px}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;background:white;font-variant-numeric:tabular-nums}th,td{padding:9px 12px;border-bottom:1px solid #ddd;white-space:nowrap;text-align:right}th:first-child{text-align:left}summary{font-weight:650;cursor:pointer}details{margin:24px 0;padding:18px;background:#eef1f5}a{color:#155da2}small{color:#566273}@media(max-width:700px){body{margin:16px}}
</style><h1>HTML20 夜间优化验收</h1><div class="lead"><strong>__OUTCOME__</strong><p>按预先记录的规则，统一保留版本为 __SELECTED__。同一版本用于全部模型和页面，没有逐页或逐模型拼接最佳结果。成功指分组通过校验且完成渲染，不代表视觉无误。</p></div>
<h2>统一保留版本的整体结果</h2>__SELECTED_TABLE__
<p>固定20张旧数据集截图，3个模型。指标均值仅在双方成功的配对页面上计算；失败计入成功率，不填补分数。Direct共享感知、分组、浅层规划、合成和视觉诊断。每组两次请求上限，Luna/GLM输出上限16k、DeepSeek32k；实际请求数和token消耗并不相等。完整DSL流程另含固定反馈，因此这张表比较整体流程，不能单独证明DSL的因果收益。</p>
<h2>本夜各版完整记录</h2><p>V13—V15均为全部20张上的开发回归。V11冻结后的新增10张记录独立保存。均值区间描述页面差异，不能代替多次模型采样或正式显著性结论。</p>__VERSIONS__
__FONT_PILOT____FRAME_PILOT__<h2>本轮改动与仍存差距</h2><p>主流程继续沿用 Mobile 的感知与分组 → 浅层规划 → 局部层次DSL → 校验与组合 → 后端编译 → 反馈。生成与纠错阶段增加边框、填色边界、实际文字宽度和字形墨迹证据；V15进一步测试嵌套树输出，并无损转换为原有DSL。V15的Direct完整复用V14结果及其失败记录；V17字体试验的两组则使用扩展后的相同证据重新生成；V18显式分离内容框和宿主框。</p>
<p>自定义字体、混合样式段落、容器间距和反馈回退仍是明确限制。RN检查是导出和类型检查，不是原生设备视觉验证。短表提示与嵌套输出格式属于实现细节，不应分别包装成论文主消融。</p>
<h2>调用与交付</h2><p>本夜相关实验按真实请求ID去重：__CALLS__ 次。失败调用也保留，历史缓存不重复累计；这不是完整上游重新运行的成本。未获取实际账单金额。已在剩余额度4%时使用1张重置卡。</p>
<p><a href="__REPORT__">完整验收记录 JSON</a> · <a href="__FROZEN__">V11冻结验证记录 JSON</a></p><small>生成时间：__TIME__。页面只展示本地截图与审计结果，不执行模型生成的网页。</small></html>'''
    substitutions = {'__OUTCOME__': outcome, '__SELECTED__': report['selected_uniform_method'].upper(),
                     '__SELECTED_TABLE__': table(report['selected_results']), '__VERSIONS__': ''.join(blocks),
                     '__FONT_PILOT__':pilot_block,
                     '__FRAME_PILOT__':frame_block,
                     '__CALLS__': str(report['budget']['unique_physical_calls']), '__REPORT__': url(report_file),
                     '__FROZEN__': url(report['frozen_validation']['path']), '__TIME__': html.escape(report['completed_utc'])}
    for old, new in substitutions.items():
        page = page.replace(old, new)
    target = destination/'index.html'; target.write_text(page)
    save(destination/'BINDINGS.json', {str(p): sha(p) for p in (report_file, Path(__file__).resolve(), target)})
    print(target)


if __name__ == '__main__':
    import sys
    build(*(Path(p).resolve() for p in sys.argv[1:]))
