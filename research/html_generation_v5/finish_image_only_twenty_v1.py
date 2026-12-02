"""Compare all60 image-only outcomes with retainedV11 on the original20 pages."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import json,subprocess,sys,html,os
from urllib.parse import quote
from viewport_v4.common import ROOT,read,save,sha
from paper_pipeline_html_v1.generation_summary import compare
from .image_only_baseline_v1 import OUT as FIRST,PAGES,MODELS
from .image_only_adapter_recovery_v1 import OUT as RECOVERY

RUN=ROOT/'outputs/html20-image-only-full20-20261110'
OUT=ROOT/'outputs/html20-image-only-full20-comparison-20261110'
PAGES=read(RUN/'PROTOCOL.json')['pages']


def main():
    OUT.mkdir(exist_ok=False);rows=[];receipts=[]
    for model in MODELS:
        for page in PAGES:
            mapping=read(RUN/'PROTOCOL.json')['result_mapping'][model][page]
            file=Path(mapping['result_file'])
            if mapping['reused']:assert sha(file)==mapping['sha256']
            r=read(file);receipts.append(dict(file=str(file),sha256=sha(file),reused_pilot=mapping['reused']))
            rows.append(dict(model=model,page=page,arm='image_only',render_status=r['status'],render_folder=r.get('folder'),result_file=str(file),result_sha256=sha(file)))
    manifest=OUT/'METRIC_INPUT.json';save(manifest,dict(rows=rows,sources=str(RUN/'SOURCES_FOR_EVALUATION_ONLY.json')))
    subprocess.run([sys.executable,str(ROOT/'outputs/html-paper-v1-matched-metrics-20261109/measure_html.py'),str(manifest),str(OUT/'metrics')],check=True)
    image_rows=read(OUT/'metrics/RESULTS.json')['rows']
    prior_file=ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json';prior=read(prior_file)
    selected=[r for r in prior['rows'] if r['page'] in PAGES and r['arm'] in ['raw','generated','full','direct_initial','direct_groups']]
    result=[]
    for model in MODELS:
        images={r['page']:r for r in image_rows if r['model']==model}
        arm=lambda a:{r['page']:r for r in selected if r['model']==model and r['arm']==a}
        c={}
        for name,a,b in [('full_vs_image_only',arm('full'),images),('shared_html_vs_image_only',arm('direct_groups'),images),('full_vs_shared_html',arm('full'),arm('direct_groups')),('raw_vs_image_only',arm('raw'),images)]:c[name]=compare(a,b)
        result.append(dict(model=model,image_only_success=sum(r['render_status']=='rendered' for r in images.values()),planned=20,comparisons=c))
    events=[json.loads(s) for root in [FIRST,RECOVERY,RUN] for f in root.rglob('requests.jsonl') for s in f.read_text().splitlines()]
    started={e['request_id'] for e in events if e['event']=='started'};closed={e['request_id'] for e in events if e['event'] in ['completed','failed']};assert not started-closed
    usage=[]
    for model in MODELS:
        subset=[e for e in events if e['model']==model];term=[e for e in subset if e['event'] in ['completed','failed']]
        known=[e['usage'] for e in term if isinstance(e.get('usage'),dict)]
        usage.append(dict(model=model,physical_calls=sum(e['event']=='started' for e in subset),terminal_counts=dict(Counter(e['event'] for e in term)),
            input_tokens=sum(u.get('input_tokens',u.get('prompt_tokens',0)) for u in known),output_tokens=sum(u.get('output_tokens',u.get('completion_tokens',0)) for u in known),
            attempts_with_unknown_usage=sum(not isinstance(e.get('usage'),dict) for e in term),billed_cost_usd=None))
    report=dict(created_utc=datetime.now(timezone.utc).isoformat(),pages=PAGES,models=result,rows=image_rows,retained_v11_rows=selected,
        unique_physical_calls_including_pilot=len(started),new_extension_physical_calls=len([e for e in events if e['event']=='started' and Path(e['request_file']).is_relative_to(RUN)]),inflight=[],usage_by_model=usage,raw_request_events=events,receipts=receipts,
        initial_orchestration=dict(success=6,planned=9,zero_request_adapter_errors=3,receipt=str(FIRST/'GENERATION_SUMMARY.json')),
        adapter_recovery=str(RECOVERY/'OFFLINE_ADAPTER_PROOF.json'),
        control_definitions={'image_only':'Original screenshot + uniform reconstruction instruction and viewport dimensions; one logical full-page generation. No OCR/group/plan/preview inputs.',
            'shared_html':'Same perception, groups, shallow plan, diagnostic correction and compositor as retainedV11; direct HTML output.',
            'retained_v11':'Existing uniform full executable DSL pipeline. All3 models useV11, no per-page/model selection.'},
        interpretation='All20 original development pages; none are newly held-out. Image-only has one logical generation/page; grouped methods have up to2/group plus shared preprocessing. Same per-call output ceilings, unequal total inference budget. Differences describe whole-system outcomes, not an isolated DSL causal effect. All outcomes and zero-call adapter failures retained.',
        bindings={str(f):sha(f) for f in [FIRST/'PROTOCOL.json',RECOVERY/'PROTOCOL.json',RUN/'PROTOCOL.json',OUT/'metrics/RESULTS.json',prior_file,Path(__file__).resolve()]})
    save(OUT/'COMPARISON.json',report)
    build_viewer(report)
    subprocess.run(['/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node',str(ROOT/'research/html_generation_v5/check_image_only_twenty_v1.cjs'),str(OUT)],check=True)
    print('IMAGE_ONLY_COMPARISON_COMPLETE',flush=True)
    for r in result:print(r['model'],r['comparisons']['full_vs_image_only'].get('ssim_gray_fullframe_v1'),flush=True)


def build_viewer(report):
    sources=read(RUN/'SOURCES_FOR_EVALUATION_ONLY.json')
    url=lambda p:quote(os.path.relpath(Path(p).resolve(),OUT),safe='/')
    data=dict(models=report['models'],pages=PAGES,usage=report['usage_by_model'],sources={p:url(v['receipt']['reference']) for p,v in sources.items()},rows=[])
    for r in report['rows']+report['retained_v11_rows']:
        if r['arm'] not in ['image_only','full','direct_groups']:continue
        data['rows'].append(dict(model=r['model'],page=r['page'],arm=r['arm'],status=r['render_status'],metrics=r['metrics'],image=url(Path(r['render_folder'])/'render/GeneratedScreen.png') if r.get('render_folder') else None))
    payload=json.dumps(data,ensure_ascii=False).replace('</','<\\/')
    template='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>纯图片 Direct 与共享前处理对照</title><style>body{font:15px/1.6 system-ui;color:#242833;background:#f5f7fa;margin:28px}h1{font-size:26px}h2{font-size:19px}.note{max-width:1150px;color:#596170}table{border-collapse:collapse;background:white;width:100%;font-variant-numeric:tabular-nums}td,th{padding:10px;border-bottom:1px solid #ddd;text-align:right}td:first-child,th:first-child{text-align:left}.panels{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;align-items:start}.panel{padding:12px;background:white}.panel img{width:100%;height:auto}.controls{position:sticky;top:0;background:#f5f7faf5;padding:12px 0}select{font:inherit;padding:8px;margin-right:18px}.positive{color:#176b41}.negative{color:#b83232}.scroll{overflow:auto}@media(max-width:900px){.panels{grid-template-columns:1fr 1fr}}</style>
<h1>纯图片 Direct 与共享前处理对照</h1><p class="note">固定原20张开发样本，三张试验输出原样复用，其余17张全部补齐。纯图片基线仅收到原图、画布尺寸和统一还原说明，一次逻辑调用生成整页HTML。保留方法统一使用V11；现有共享前处理HTML对照继续保留。三模型分别统计，没有逐页选稿。</p><p class="note">每次输出上限相同：Luna/GLM16K、DeepSeek32K；总推理预算不同，不能据此声称同预算或单独DSL的因果收益。初次编排有3个DeepSeek本地适配错误、零API请求，修复适配后补跑；另外6个已完成结果原样保留。60个最终结果全部进入统计，失败不隐藏。</p>
<h2>同20张平均SSIM</h2><div class="scroll"><table id="overview"></table></div>
<div class="controls"><label>模型 <select id="model"></select></label><label>样本 <select id="page"></select></label></div><div class="panels" id="panels"></div>
<h2>该模型的14项配对指标：完整V11 − 纯图片Direct</h2><div class="scroll"><table id="metrics"></table></div><h2>纯图片基线实际调用量（含三页试验）</h2><table id="usage"></table><p class="note">所有指标按原分辨率整图计算，没有对齐、裁剪或遮罩。20张都是开发样本，不能外推为留出集结论或模型分布上的显著提升。费用未取得，保留未知。截图链接不执行生成的HTML。</p>
<script>const D=__DATA__, $=x=>document.getElementById(x),fmt=x=>typeof x==='number'?x.toFixed(5):'—',esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));D.models.forEach(m=>$('model').add(new Option(m.model,m.model)));D.pages.forEach(p=>$('page').add(new Option(p,p)));$('overview').innerHTML='<tr><th>模型</th><th>纯图片成功</th><th>纯图片</th><th>共享前处理HTML</th><th>完整V11</th><th>V11−纯图片</th><th>V11−共享HTML</th></tr>'+D.models.map(m=>{let a=m.comparisons.full_vs_image_only.ssim_gray_fullframe_v1||{},b=m.comparisons.shared_html_vs_image_only.ssim_gray_fullframe_v1||{},c=m.comparisons.full_vs_shared_html.ssim_gray_fullframe_v1||{};return '<tr><td>'+esc(m.model)+'</td><td>'+m.image_only_success+'/20</td><td>'+fmt(a.comparator)+'</td><td>'+fmt(b.candidate)+'</td><td>'+fmt(a.candidate)+'</td><td>'+fmt(a.delta)+'</td><td>'+fmt(c.delta)+'</td></tr>'}).join('');
function refresh(){let m=$('model').value,p=$('page').value;let panels=[['source','源图'],['image_only','纯图片Direct'],['direct_groups','共享前处理HTML'],['full','完整V11']];$('panels').innerHTML=panels.map(([a,title])=>{let r=D.rows.find(r=>r.model===m&&r.page===p&&r.arm===a),src=a==='source'?D.sources[p]:r?.image;return '<div class="panel"><b>'+title+'</b><p>'+(a==='source'?'原始截图':esc(r?.status)+' · SSIM '+fmt(r?.metrics?.ssim_gray_fullframe_v1))+'</p>'+(src?'<a href="'+src+'" target="_blank"><img src="'+src+'" alt="'+title+'"></a>':'无成功截图')+'</div>'}).join('');let stats=D.models.find(x=>x.model===m).comparisons.full_vs_image_only;$('metrics').innerHTML='<tr><th>指标</th><th>配对n</th><th>V11</th><th>纯图片</th><th>差值</th><th>胜/负/平</th></tr>'+Object.entries(stats).map(([k,v])=>'<tr><td>'+esc(k)+'</td><td>'+v.n+'</td><td>'+fmt(v.candidate)+'</td><td>'+fmt(v.comparator)+'</td><td>'+fmt(v.delta)+'</td><td>'+v.wins+'/'+v.losses+'/'+v.ties+'</td></tr>').join('')};$('model').onchange=refresh;$('page').onchange=refresh;refresh();$('usage').innerHTML='<tr><th>模型</th><th>物理调用</th><th>输入tokens</th><th>输出tokens</th><th>费用</th></tr>'+D.usage.map(x=>'<tr><td>'+esc(x.model)+'</td><td>'+x.physical_calls+'</td><td>'+x.input_tokens+'</td><td>'+x.output_tokens+'</td><td>未知</td></tr>').join('');</script></html>'''
    (OUT/'index.html').write_text(template.replace('__DATA__',payload))
    save(OUT/'VIEWER_BINDINGS.json',{str(p):sha(p) for p in [OUT/'COMPARISON.json',OUT/'index.html',Path(__file__).resolve()]})


if __name__=='__main__':main()
