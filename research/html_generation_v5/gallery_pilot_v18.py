"""Local, image-only acceptance viewer; never execute model-generated HTML."""
import html
import json
import os
from pathlib import Path
from urllib.parse import quote
from viewport_v4.common import read,save,sha


def build(summary,destination):
    report=read(summary);run=Path(report['run']);protocol=read(run/'PROTOCOL.json');cases=read(protocol['sources']);cohort=read(protocol['cohort'])
    pilot=read(run/'DEVELOPMENT_PLAN.json')['pilot_pages']
    protocol=dict(protocol,pages=pilot);cohort=dict(cohort,original10=pilot,extension10=[])
    for model in report['models'].values():
        for split in ('all20','development10'):
            for coverage in model[split]['coverage'].values():
                coverage['planned']=len(pilot)
                coverage['completed_render_fraction']=coverage['statuses'].get('rendered',0)/len(pilot)
    regression = 'All20 are now development/regression' in protocol.get('cohort_use','')
    intro = ('固定20张源图，3张试验和新增10张均用于本轮开发回归。前几轮已使用全部3张的结果调整流程，因此本轮不属于新的留出集验证。V11冻结后的新增10张结果单独保留。' if regression else '固定20张源图，分别报告3张试验开发样本与新增10张。方法在新增10张的局部生成前冻结；共享的源图浅层规划提前准备。')
    method_extra = ('本轮额外测量当前字体和实际文本的单行宽度，并对两组统一执行新增换行验收：若纠错新增源图单行的换行，则保留该组首次结构通过的结果。源图四边一致的大面积填色可由两个被包含的功能组共同确认，生成同一共享底色层。' if regression else '')
    method_extra += '本轮将固定的分组宿主框与模型生成的内容框分开：模型直接生成内容框方向、尺寸、边距和内部层级，再降为既有 Mobile DSL。保留 V17 的 Arial、Georgia、Verdana 生成选项与相同字体证据。DSL 全部新生成；Luna/DeepSeek Direct 完整复用 V17 的相同请求，GLM 两臂均提高到32K并新生成。RN 使用显式平台映射，Android 为通用字体回退，尚不代表原生字形一致。'
    intro = '固定20张中的1492、1963、2818三张内容框开发试验；模型生成内容框并显式决定方向和尺寸。其余17张只有通过预先记录的开发标准后才运行。本页仅报告这三张，不能视作20张结果。'
    destination.mkdir(exist_ok=False)
    url=lambda file:quote(os.path.relpath(Path(file).resolve(),destination.resolve()),safe='/')
    data=dict(models=report['models'],pages=protocol['pages'],development=cohort['original10'],extension=cohort['extension10'],sources={p:url(c['entry']['receipt']['reference']) for p,c in cases.items()},rows=[])
    for row in report['rows']:
        result=read(row['result_file'])
        data['rows'].append(dict(model=row['model'],page=row['page'],arm=row['arm'],status=row['render_status'],metrics=row['metrics'],
             image=url(Path(row['render_folder'])/'render/GeneratedScreen.png') if row.get('render_folder') else None,
             reason=result.get('reason'),geometry_issues=result.get('geometry_issues')))
    payload=json.dumps(data,ensure_ascii=False).replace('</','<\\/')
    page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>V18 内容框三页开发试验</title>
<style>body{font:15px/1.6 system-ui,sans-serif;color:#20232b;margin:28px;background:#f6f7fa}h1{font-size:26px}h2{font-size:19px;margin-top:28px}p{max-width:1100px}select{font:inherit;padding:7px 12px;margin:5px 12px 5px 0}table{border-collapse:collapse;background:white;width:100%;font-variant-numeric:tabular-nums}th,td{padding:8px 12px;text-align:right;border-bottom:1px solid #ddd}th:first-child,td:first-child{text-align:left}.controls{position:sticky;top:0;background:#f6f7faf5;padding:12px 0;z-index:2}.images{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;align-items:start}.panel{background:white;padding:12px;min-width:0}.panel img{width:100%;height:auto;border:1px solid #ddd}.caption{min-height:60px}.muted{color:#626a77;font-size:13px}.positive{color:#14663c}.negative{color:#b12b31}details{margin:22px 0}.tablewrap{overflow:auto}@media(max-width:850px){body{margin:14px}.images{grid-template-columns:1fr}}</style>
<h1>V18 内容框三页开发试验</h1><p>__INTRO__所有失败和回退均保留，同一版本按固定规则接受输出，没有逐页挑选最优结果。</p>
<div class="controls"><label>统计范围 <select id="split"><option value="all20">全部3张</option><option value="development10">3张试验</option></select></label><label>模型 <select id="model"></select></label><label>样本 <select id="page"></select></label><label>流程阶段 <select id="arm"><option value="full">完整流程</option><option value="generated">模型校验后、固定反馈前</option><option value="raw">首次结构通过、预览反馈前</option></select></label></div>
<h2>整体收益</h2><p class="muted">SSIM越高越好，LPIPS越低越好。成功指全部分组通过验证并完成渲染，不等于视觉无误。均值与差值按双方成功的同一批样本计算；成功数单独展示。调用上限与输出token上限一致，实际消耗见审计记录。Direct采用相同感知输入、浅层规划和分组框架。</p><div class="tablewrap"><table id="overview"></table></div>
<h2 id="pageTitle"></h2><div class="images"><div class="panel"><div class="caption">源图</div><a id="sourceLink" target="_blank"><img id="source" alt="原始源图"></a></div><div class="panel"><div class="caption" id="oursCaption"></div><a id="oursLink" target="_blank"><img id="ours" alt="分层DSL流程生成结果"></a></div><div class="panel"><div class="caption" id="directCaption"></div><a id="directLink" target="_blank"><img id="direct" alt="相同输入及预算的Direct结果"></a></div></div><p class="muted">点击图片查看原始分辨率。页面仅展示截图，不执行生成的HTML。</p>
<details open><summary>该模型的全部14项指标</summary><div class="tablewrap"><table id="metrics"></table></div></details>
<details><summary>逐页SSIM与状态</summary><div class="tablewrap"><table id="pagesTable"></table></div></details>
<details><summary>流程和论文口径</summary><p>主逻辑沿用 Mobile：共享感知与分组 → 浅层规划 → 组内层次 DSL → 校验与组合 → 后端编译 → 固定反馈。列宽、字号、内容内边距和分组边界先由模型生成；诊断将源图与预览的坐标差交给模型，在剩余的一次纠错额度内修改。__METHOD_EXTRA__</p><p>两个方法共享感知输入、浅层规划、源图字体宽度证据、画布合成和模型预览诊断。__BUDGET_TEXT__完整 DSL 流程还执行既有的确定性 DSL 反馈，所以主表比较整体流程，不能据此声称单独 DSL 的因果收益。HTML 每次处理一组，与旧 Mobile 的最多三组批处理不同；Mobile 尚未重跑本轮扩展的视觉纠错规则。</p><p>“首次结构通过”可能已经经历结构重试，但不含模型预览修正；“模型校验后”包含预览修正；“完整流程”再增加固定反馈。短表提示、字段提示和边界提示属于生成与校验实现，不应分别包装为论文主消融。</p></details>
<p class="muted">统计用途：开发验证。三张均为反复使用的开发样本，不能代表整个网页分布，也不是新留出集。Bootstrap区间为探索性描述，每页仅有一次方法实现，不能衡量模型随机性。RN证据为编译和类型检查，不等于原生渲染验证。源图和指标均按原分辨率整图计算，没有对齐、裁剪或遮罩。</p>
<script>const D=__DATA__;const lower=new Set(['lpips_alex_v01','mae_rgb_01','rmse_rgb_01','deltaE2000_pixel_mean','deltaE2000_pixel_p95','matched_center_distance_diagonal']);const $=s=>document.getElementById(s);const fmt=(v,n=5)=>typeof v==='number'?v.toFixed(n):'—';const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
Object.keys(D.models).forEach(m=>$('model').add(new Option(m,m)));D.pages.forEach(p=>$('page').add(new Option(p+(D.extension.includes(p)?' · 新增':' · 旧页'),p)));
function row(m,p,a){return D.rows.find(r=>r.model===m&&r.page===p&&r.arm===a)}
function comparison(a){return a==='raw'?'raw_vs_direct_initial':a==='generated'?'generated_vs_direct':'full_vs_direct'}
function directArm(a){return a==='raw'?'direct_initial':'direct_groups'}
function refresh(){const model=$('model').value,split=$('split').value,arm=$('arm').value,cmp=comparison(arm),da=directArm(arm);const selected=split==='all20'?D.pages:split==='development10'?D.development:D.extension;
const previousPage=$('page').value;$('page').replaceChildren(...selected.map(p=>new Option(p+(D.extension.includes(p)?' · 新增':' · 旧页'),p)));if(selected.includes(previousPage))$('page').value=previousPage;
$('overview').innerHTML='<tr><th>模型</th><th>流程成功/计划</th><th>Direct成功/计划</th><th>配对n</th><th>流程SSIM</th><th>Direct SSIM</th><th>差值</th><th>95%区间</th><th>流程LPIPS</th><th>Direct LPIPS</th></tr>'+Object.entries(D.models).map(([m,x])=>{const d=x[split],s=d[cmp].ssim_gray_fullframe_v1||{},l=d[cmp].lpips_alex_v01||{},ok=a=>((d.coverage[a].statuses.rendered||0)+'/'+d.coverage[a].planned);return '<tr><td>'+esc(m)+'</td><td>'+ok(arm)+'</td><td>'+ok(da)+'</td><td>'+(s.n||0)+'</td><td>'+fmt(s.candidate)+'</td><td>'+fmt(s.comparator)+'</td><td class="'+(s.delta>=0?'positive':'negative')+'">'+fmt(s.delta)+'</td><td>'+((s.paired_bootstrap_95||[]).map(v=>fmt(v,4)).join(' ～ ')||'—')+'</td><td>'+fmt(l.candidate)+'</td><td>'+fmt(l.comparator)+'</td></tr>'}).join('');
const p=$('page').value;$('pageTitle').textContent='样本 '+p+' · '+model+' · '+$('arm').selectedOptions[0].text;
$('source').src=D.sources[p];$('sourceLink').href=D.sources[p];for(const [id,a,title] of [['ours',arm,'分层DSL流程'],['direct',da,'Direct']]){const r=row(model,p,a);$(id).hidden=!r?.image;if(r?.image){$(id).src=r.image;$(id+'Link').href=r.image;}$(id+'Caption').innerHTML=title+'<br>'+esc(r?.status||'未运行')+' · SSIM '+fmt(r?.metrics?.ssim_gray_fullframe_v1)+' · LPIPS '+fmt(r?.metrics?.lpips_alex_v01)+(r?.reason?'<br>'+esc(r.reason):'');}
const stats=D.models[model][split][cmp];$('metrics').innerHTML='<tr><th>指标</th><th>n</th><th>流程</th><th>Direct</th><th>差值</th><th>胜/负/平</th><th>差值95%区间</th></tr>'+Object.keys(D.rows.find(r=>r.metrics&&Object.keys(r.metrics).length)?.metrics||{}).map(k=>{const v=stats[k]||{n:0,wins:0,losses:0,ties:0,paired_bootstrap_95:[]};return '<tr><td>'+esc(k)+(lower.has(k)?' ↓':' ↑')+'</td><td>'+v.n+'</td><td>'+fmt(v.candidate)+'</td><td>'+fmt(v.comparator)+'</td><td>'+fmt(v.delta)+'</td><td>'+v.wins+'/'+v.losses+'/'+v.ties+'</td><td>'+(v.paired_bootstrap_95.map(x=>fmt(x)).join(' ～ ')||'—')+'</td></tr>'}).join('');
$('pagesTable').innerHTML='<tr><th>页</th><th>流程状态</th><th>Direct状态</th><th>流程SSIM</th><th>Direct SSIM</th><th>差值</th></tr>'+selected.map(p=>{const a=row(model,p,arm),b=row(model,p,da),x=a?.metrics?.ssim_gray_fullframe_v1,y=b?.metrics?.ssim_gray_fullframe_v1;return '<tr><td>'+p+'</td><td>'+esc(a?.status||'未运行')+'</td><td>'+esc(b?.status||'未运行')+'</td><td>'+fmt(x)+'</td><td>'+fmt(y)+'</td><td>'+fmt(typeof x==='number'&&typeof y==='number'?x-y:null)+'</td></tr>'}).join('');}
for(const id of ['model','page','arm','split'])$(id).addEventListener('change',refresh);refresh();</script></html>'''.replace('__INTRO__',intro).replace('__METHOD_EXTRA__',method_extra).replace('__DATA__',payload).replace('__BUDGET_TEXT__', '每组最多三次真实请求：首次、至多一次结构纠错、至多一次视觉纠错。结构重试后仍保留一次视觉纠错。' if protocol['group_physical_cap']==3 else '每组最多两次真实请求，结构纠错优先占用第二次；只有额度剩余时才做视觉纠错。')
    (destination/'index.html').write_text(page)
    save(destination/'BINDINGS.json',{str(summary):sha(summary),str(Path(__file__).resolve()):sha(__file__),str(destination/'index.html'):sha(destination/'index.html')})
    print(destination/'index.html')


if __name__=='__main__':
    import sys
    build(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
