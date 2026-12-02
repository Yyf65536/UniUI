"""Append-only metric batches and a complete, failure-inclusive experiment table."""
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
from itertools import product
import argparse,fcntl,html,json,os,statistics,subprocess,sys
import numpy as np
from urllib.parse import quote
from .ablation_paths_v2 import factorial_root, supplemental_roots, backend_root, budget_root, repeat_factorial_root
from viewport_v4.common import ROOT,read,save,sha
from paper_pipeline_html_v1.generation_summary import LOWER
from .ablation_matrix_v1 import OUT
from .image_only_baseline_v1 import MODELS

CONTROLS=ROOT/'outputs/html20-ablation-controls-v2-20261110'

def funding_interruption(model,page,arm,file,result):
    """Keep a valid predecessor distinct from a completed planned experiment."""
    blocker=OUT/'FUNDING_BLOCKER.json'
    if not blocker.exists() or read(blocker)['status']!='waiting_for_user_funding':return []
    if model not in read(blocker)['models']:return []
    if result['status']=='not_run':return ['not yet run while provider balance is unavailable']
    if str(result.get('reason','')).startswith('StopRun:'):return [str(file)]
    if not arm.startswith('g') or '_' not in arm:return []
    config,stage=arm.split('_',1);root=factorial_root(int(config[1]),int(config[3]))
    representation='html' if stage.startswith('direct_') else 'dsl'
    phase='FIRST' if stage in ['raw','direct_initial'] else 'FINAL'
    interrupted=[]
    for f in (root/model/'groups'/page/representation).glob('*/'+phase+'.json'):
        value=read(f)
        if any(str(value.get(k,'')).startswith('StopRun:') for k in ['reason','correction_error']):interrupted.append(str(f))
    return interrupted

def compare(left,right):
    paired=sorted(set(left)&set(right),key=int);result={}
    metrics=sorted({k for table in (left,right) for row in table.values() for k in (row.get('metrics') or {})})
    for metric in metrics:
        def value(table,p):return (table[p].get('metrics') or {}).get(metric)
        pages=[p for p in paired if all(isinstance(value(t,p),(int,float)) and np.isfinite(value(t,p)) for t in [left,right])]
        if not pages:continue
        a=np.array([value(left,p) for p in pages]);b=np.array([value(right,p) for p in pages]);delta=a-b;direction=-1 if metric in LOWER else 1
        bootstrap=delta[np.random.default_rng(20261110).integers(0,len(pages),(20000,len(pages)))].mean(axis=1)
        result[metric]=dict(pages=pages,n=len(pages),candidate=float(a.mean()),comparator=float(b.mean()),delta=float(delta.mean()),wins=int((direction*delta>1e-10).sum()),losses=int((direction*delta < -1e-10).sum()),ties=int((abs(delta)<=1e-10).sum()),paired_bootstrap_95=np.quantile(bootstrap,[.025,.975]).tolist(),bootstrap_seed=20261110)
    return result

def label(arm):
    known={'image_only':'纯图片 Direct','raw_perception':'原始 OCR/UIED Direct','image_only_feedback':'纯图片 + 一轮反馈','raw_perception_feedback':'原始识别 + 一轮反馈','image_only_budget':'纯图片 · 同调用上限','raw_perception_budget':'原始识别 · 同调用上限','dsl_model_backend':'相同最终 DSL → 模型 HTML 后端','no_structural_repair':'去结构纠错（首次响应重放）'}
    if arm in known:return known[arm]
    stages={'raw':'DSL 首次合格','generated':'DSL 模型反馈后','full':'完整流程','direct_initial':'整理证据 HTML 首次合格','direct_groups':'整理证据 HTML 模型反馈后'}
    if arm.startswith('historical_'):return '历史 V11 · '+stages[arm[len('historical_'):]]
    prefix,stage=arm.split('_',1)
    return f"分组{prefix[1]} / 裁剪{prefix[3]} · "+stages[stage]


def inventory():
    p=read(CONTROLS/'PROTOCOL.json');pages=p['pages'];mapping=read(CONTROLS/'PRIOR_MAPPING.json')
    tracefile=OUT/('BACKEND_TRACE_RECHECK_V4_ALL_MODELS.json' if (OUT/'BACKEND_TRACE_RECHECK_V4_ALL_MODELS.json').exists() else 'BACKEND_TRACE_RECHECK_V3.json')
    traces={(r['model'],r['page']):r for r in read(tracefile)['rows']} if tracefile.exists() else {}
    old=read(ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json')['rows']
    mappings=[]
    for m in MODELS:
        for page in pages:
            for arm in ['image_only','raw_perception']:
                mappings.append((m,page,arm,Path(mapping[arm][m][page]['result_file']),'retained_first_output'))
            for arm in ['image_only_feedback','raw_perception_feedback','image_only_budget','raw_perception_budget','dsl_model_backend']:
                file=(backend_root(m)/m/f'page-{page}/RESULT.json') if arm=='dsl_model_backend' else CONTROLS/m/arm/f'page-{page}/RESULT.json'
                if arm.endswith('_budget'):file=budget_root()/m/arm/f'page-{page}/RESULT.json'
                mappings.append((m,page,arm,file,'new'))
            for g,c in product([0,1],repeat=2):
                run=factorial_root(g,c)
                for arm in ['raw','generated','full','direct_initial','direct_groups']:
                    mappings.append((m,page,f'g{g}c{c}_{arm}',run/m/arm/f'page-{page}/RESULT.json','fresh_factorial'))
            mappings.append((m,page,'no_structural_repair',ROOT/'outputs/html20-ablation-structure-funding-v1-20261110'/m/f'page-{page}/RESULT.json','offline_first_response_replay'))
    rows=[]
    for m,p,a,f,kind in mappings:
        r=read(f) if f.exists() else dict(status='not_run')
        interrupted=funding_interruption(m,p,a,f,r)
        trace=traces.get((m,p)) if a=='dsl_model_backend' else None
        if trace:assert trace['result_sha256']==sha(f)
        rows.append(dict(model=m,page=p,arm=a,render_status='suspended_funding' if interrupted else r['status'],observed_render_status=r['status'],
                         protocol_complete=not interrupted and r['status']!='not_run',funding_interruption_records=interrupted,
                         mapping_contract=trace['corrected_attribute_check'] if trace else r.get('mapping_contract'),mapping_contract_original=r.get('mapping_contract'),mapping_contract_recheck=str(tracefile) if trace else None,
                         render_folder=r.get('folder') if r['status']=='rendered' else None,
                         result_file=str(f),result_sha256=sha(f) if f.exists() else None,failure=r.get('reason'),provenance=kind))
    rows += [dict(r,arm='historical_'+r['arm'],provenance='frozen_v11') for r in old]
    return pages,rows


def load_metric_cache():
    sources=[ROOT/'outputs/html20-image-only-full20-comparison-20261110/COMPARISON.json',ROOT/'outputs/html20-raw-perception-full20-comparison-20261110/COMPARISON.json',ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json']
    sources += sorted(OUT.glob('metric-batch-*/RESULTS.json'))+sorted(OUT.glob('repeat-metric-batch-*/RESULTS.json'))
    cache={}
    for f in sources:
        for r in read(f)['rows']:
            if r.get('result_sha256') and r.get('metrics') is not None:
                cache[r['result_sha256']]=r
                if r.get('image_sha256'):cache['image:'+r['page']+':'+r['image_sha256']]=r
    return cache

def reuse_identical_pixels(rows,cache):
    for r in rows:
        if r['render_status']!='rendered' or r.get('result_sha256') in cache:continue
        image_hash=sha(Path(r['render_folder'])/'render/GeneratedScreen.png')
        known=cache.get('image:'+r['page']+':'+image_hash)
        if known:
            cache[r['result_sha256']]=known
            r['metric_identity_reuse']=dict(source_page=r['page'],image_sha256=image_hash,measured_result_sha256=known['result_sha256'],reason='Same frozen source page and byte-identical rendered screenshot; reuse deterministic metrics only, not generation success or sampling counts.')

def deduplicate_pending_pixels(rows):
    unique={}
    for r in rows:
        key=(r['page'],sha(Path(r['render_folder'])/'render/GeneratedScreen.png'))
        unique.setdefault(key,r)
    return list(unique.values())


def main(measure=False):
    OUT.mkdir(exist_ok=True)
    current=OUT/'RESULTS_CURRENT.json'
    if current.exists():
        snapshots=OUT/'report-snapshots';snapshots.mkdir(exist_ok=True)
        copy=snapshots/(sha(current)+'.json')
        if not copy.exists():copy.write_bytes(current.read_bytes())
    pages,rows=inventory();cache=load_metric_cache();reuse_identical_pixels(rows,cache)
    pending=[r for r in rows if r['render_status']=='rendered' and r.get('result_sha256') not in cache]
    # Same result file can label a stage and an auxiliary diagnostic; measure once.
    pending=deduplicate_pending_pixels(list({r['result_sha256']:r for r in pending}.values()))
    if measure and pending:
        i=1
        while (OUT/f'metric-batch-{i:03d}').exists():i+=1
        manifest=OUT/f'METRIC_INPUT_{i:03d}.json';save(manifest,dict(rows=pending,sources=str(CONTROLS/'SOURCES.json')))
        subprocess.run([sys.executable,str(ROOT/'outputs/html-paper-v1-matched-metrics-20261109/measure_html.py'),str(manifest),str(OUT/f'metric-batch-{i:03d}')],cwd=ROOT,check=True)
        cache=load_metric_cache();reuse_identical_pixels(rows,cache)
    for r in rows:
        measured=cache.get(r.get('result_sha256')) if r['render_status']=='rendered' else None
        r['metrics']=measured['metrics'] if measured else None
        r['measurement_status']=measured.get('measurement_status','evaluated') if measured else 'pending' if r['render_status']=='rendered' else 'unavailable_no_render'
    models=[]
    arms=list(dict.fromkeys(r['arm'] for r in rows))
    for m in MODELS:
        modelrows=[r for r in rows if r['model']==m];data={}
        byarm=lambda a:{r['page']:r for r in modelrows if r['arm']==a}
        for a in arms:
            subset=list(byarm(a).values());names={k for r in subset for k in (r.get('metrics') or {})}
            means={k:statistics.mean([r['metrics'][k] for r in subset if r.get('metrics') and isinstance(r['metrics'].get(k),(int,float))]) for k in names if any(r.get('metrics') and isinstance(r['metrics'].get(k),(int,float)) for r in subset)}
            data[a]=dict(planned=20,statuses=dict(Counter(r['render_status'] for r in subset)),success=sum(r['render_status']=='rendered' for r in subset),
                         backend_node_trace_checked=sum(r.get('mapping_contract') is not None for r in subset),backend_node_trace_passed=sum(bool((r.get('mapping_contract') or {}).get('complete_node_trace')) for r in subset),
                         measured=sum(r.get('metrics') is not None for r in subset),means=means,
                         historical_full_minus_arm=compare(byarm('historical_full'),byarm(a)),fresh_full_minus_arm=compare(byarm('g1c1_full'),byarm(a)))
        interactions={}
        for g,c in product([0,1],repeat=2):
            keys=[f'g{g}c{c}_{x}' for x in ['generated','raw','direct_groups','direct_initial']]
            tables=[byarm(a) for a in keys];values=[];used=[]
            for p in pages:
                if all(t.get(p,{}).get('metrics') for t in tables):
                    vals=[t[p]['metrics']['ssim_gray_fullframe_v1'] for t in tables]
                    values.append(vals[0]-vals[1]-vals[2]+vals[3]);used.append(p)
            interactions[f'g{g}c{c}_D_by_F']=dict(n=len(values),pages=used,ssim_difference_in_differences=statistics.mean(values) if values else None,
                interpretation='(DSL after-before model feedback) minus (HTML after-before same correction policy). Excludes final deterministic DSL feedback.')
        models.append(dict(model=m,arms=data,interactions=interactions))
    roots=[ROOT/'outputs/html20-ablation-controls-v1-20261110',CONTROLS,budget_root(),ROOT/'outputs/html20-ablation-backend-v1-20261110',ROOT/'outputs/html20-ablation-repeats-v1-20261110']+[factorial_root(g,c) for g,c in product([0,1],repeat=2)]+supplemental_roots()
    events=[json.loads(s) for root in roots for f in root.rglob('requests.jsonl') for s in f.read_text().splitlines()]
    historical_ids={r['request_id'] for r in read(ROOT/'outputs/html20-through-three-arms20-accounting-v2-20261110.json')['requests']}
    starts={e['request_id']:e for e in events if e['event']=='started' and e['request_id'] not in historical_ids};ends={e['request_id']:e for e in events if e['event'] in ('completed','failed') and e['request_id'] not in historical_ids}
    usages=[]
    for m in MODELS:
        terms=[e for e in ends.values() if e['model']==m];known=[e['usage'] for e in terms if isinstance(e.get('usage'),dict)]
        reasoning=[(u.get('output_tokens_details') or u.get('completion_tokens_details') or {}).get('reasoning_tokens') for u in known]
        usages.append(dict(model=m,new_physical_calls=sum(e['model']==m for e in starts.values()),completed=len(terms),terminal_outcomes=dict(Counter(e.get('outcome','unspecified') for e in terms)),reasoning_tokens=sum(x for x in reasoning if isinstance(x,int)),unknown_reasoning_usage_attempts=len(terms)-sum(isinstance(x,int) for x in reasoning),
            input_tokens=sum(u.get('input_tokens',u.get('prompt_tokens',0)) or 0 for u in known),output_tokens=sum(u.get('output_tokens',u.get('completion_tokens',0)) or 0 for u in known),
            known_attempt_seconds=sum(e.get('wall_seconds',0) for e in terms),unknown_usage_attempts=sum(not isinstance(e.get('usage'),dict) for e in terms),billed_cost_usd=None))
    complete=all(r['render_status'] not in ['not_run','suspended_funding'] and r['measurement_status']!='pending' for r in rows)
    report=dict(updated_utc=datetime.now(timezone.utc).isoformat(),status='render_metric_table_complete' if complete else 'blocked_api_balance' if (OUT/'FUNDING_BLOCKER.json').exists() and read(OUT/'FUNDING_BLOCKER.json')['status']=='waiting_for_user_funding' else 'in_progress',
        pages=pages,models=models,rows=rows,new_call_accounting=usages,inflight=[starts[k] for k in starts.keys()-ends.keys()],
        retained_historical_results_read_only=True,model_pooling=False,quality_selection=False,
        limitations=read(OUT/'MATRIX.json')['statistical_limits'])
    save(OUT/'RESULTS_CURRENT.json',report)
    e=html.escape;parts=['<!doctype html><meta charset="utf-8"><title>HTML20 完整消融结果</title><style>body{font:14px/1.55 system-ui;margin:28px;color:#202735}table{border-collapse:collapse;width:100%;margin-bottom:24px}td,th{padding:8px;border:1px solid #dce2eb;text-align:right}td:first-child,th:first-child{text-align:left}th{background:#edf2fa}details{margin:12px}img{width:31%;vertical-align:top}.pending{color:#a65a00}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>',
        '<h1>HTML20 完整对照与消融结果</h1><p class="pending">'+e(report['status'])+' · '+e(report['updated_utc'])+'</p><p><a href="matrix.html">完整实验定义与表单</a> · <a href="auxiliary.html">重复采样与预算轨迹</a> · 全20页保留；三个模型分别统计。均值只在成功且已完成度量的输出上计算，失败和待运行不作零分。</p>']
    statsfile='PAIRED_STATISTICS_V2.json' if report['status']=='render_metric_table_complete' or (OUT/'PAIRED_STATISTICS_V2.json').exists() else 'COMPLETED_MODEL_STATISTICS.json'
    if report['status']=='render_metric_table_complete':parts.append('<p><a href="final.html">最终实验总表：主要结果、配对检验、重复性和实际调用</a></p>')
    reviewfile='all20-full-funded-review/MANUAL_REVIEW.json' if (OUT/'all20-full-funded-review/MANUAL_REVIEW.json').exists() else 'all20-full-review/MANUAL_REVIEW.json'
    parts.append('<p><a href="REVIEW_COVERAGE.json">审稿意见覆盖范围</a> · <a href="ARM_CALL_ACCOUNTING.json">分模型实际调用与tokens</a> · <a href="ALL_PHYSICAL_ACCOUNTING.json">全部物理请求账本</a> · <a href="'+statsfile+'">完整模型的预定配对检验</a> · <a href="'+reviewfile+'">原20页图片审查</a></p>')
    if report['status']=='blocked_api_balance':parts.append('<p class="pending">GLM / DeepSeek 第三方主账户余额不足；相同请求共三次尝试后仍返回403。资金中断与结构失败分别记录。中断前的有效预览仍保留，但不当作该实验按计划完成的端点；当前部分均值不能作最终20页结论。</p>')
    num=lambda v:'—' if v is None else f'{v:.4f}'
    core=['image_only','raw_perception','image_only_feedback','raw_perception_feedback','image_only_budget','raw_perception_budget','g1c1_full']
    parts.append('<h2>主要对照 · SSIM（成功数/20）</h2><p>仅在该组20张全部产生最终状态后展示均值；全体配对差和失败另列。</p><div style="overflow-x:auto"><table><tr><th>模型</th>'+''.join('<th>'+e(label(a))+'</th>' for a in core)+'</tr>')
    for item in models:
        vals=[]
        for a in core:
            v=item['arms'][a];closed=not any(v['statuses'].get(s) for s in ['not_run','suspended_funding']) and v['measured']==v['success']
            vals.append((num(v['means'].get('ssim_gray_fullframe_v1')) if closed else '待充值' if v['statuses'].get('suspended_funding') else '运行中')+f" ({v['success']}/20)")
        parts.append('<tr><td>'+e(item['model'])+'</td>'+''.join('<td>'+e(v)+'</td>' for v in vals)+'</tr>')
    parts.append('</table></div>')
    for item in models:
        parts+=['<h2>'+e(item['model'])+'</h2><table><tr><th>实验</th><th>渲染成功/20</th><th>已度量</th><th>SSIM↑</th><th>LPIPS↓</th><th>MS-SSIM↑</th><th>新Full−该组 (n)</th><th>状态</th></tr>']
        for a,r in item['arms'].items():
            d=r['fresh_full_minus_arm'].get('ssim_gray_fullframe_v1',{})
            vals=[label(a),f"{r['success']}/20",r['measured'],num(r['means'].get('ssim_gray_fullframe_v1')),num(r['means'].get('lpips_alex_v01')),num(r['means'].get('ms_ssim_rgb')),num(d.get('delta'))+' ('+str(d.get('n',0))+')',str(r['statuses'])]
            parts.append('<tr>'+''.join('<td>'+e(str(v))+'</td>' for v in vals)+'</tr>')
        parts.append('</table>')
        backend=item['arms']['dsl_model_backend']
        if backend['backend_node_trace_checked']:parts.append('<p>模型HTML后端节点标识完整：'+str(backend['backend_node_trace_passed'])+'/'+str(backend['backend_node_trace_checked'])+'。这是结构追踪检查，不能代表视觉布局正确；渲染成功、映射合格和视觉指标分别报告。</p>')
        parts.append('<details><summary>全部14指标、配对区间与交互</summary><pre>'+e(json.dumps(item,ensure_ascii=False,indent=2))+'</pre></details>')
        metric_names=sorted({k for v in item['arms'].values() for k in v['means']})
        parts.append('<details><summary>14指标完整均值表（横向滚动）</summary><div style="overflow-x:auto"><table><tr><th>实验</th>'+''.join('<th>'+e(k)+'</th>' for k in metric_names)+'</tr>')
        for a,v in item['arms'].items():parts.append('<tr><td>'+e(label(a))+'</td>'+''.join('<td>'+num(v['means'].get(k))+'</td>' for k in metric_names)+'</tr>')
        parts.append('</table></div></details>')
    parts.append('<details open><summary>本轮调用量（历史复用费用另列，未知费用不估成零）</summary><pre>'+e(json.dumps(usages,ensure_ascii=False,indent=2))+'</pre></details>')
    nativefile='NATIVE_FINAL_AUDIT.json' if (OUT/'NATIVE_FINAL_AUDIT.json').exists() else 'NATIVE_BACKEND_RECHECK.json'
    parts.append('<p><a href="ARM_CALL_ACCOUNTING.json">各组实际调用、tokens、推理tokens和耗时账本</a> · <a href="ALL_PHYSICAL_ACCOUNTING.json">全部历史及本轮去重请求账本</a> · <a href="'+nativefile+'">RN 后端复核</a></p>')
    sources=read(CONTROLS/'SOURCES.json');url=lambda f:quote(os.path.relpath(Path(f),OUT),safe='/')
    for m in MODELS:
        parts.append('<details><summary>'+e(m)+' 全部图片与失败</summary>')
        for p in pages:
            parts.append('<details><summary>page '+p+'</summary><p>源图</p><img src="'+url(sources[p]['receipt']['reference'])+'">')
            for r in rows:
                if r['model']==m and r['page']==p:
                    parts.append('<div><p>'+e(r['arm']+' · '+r['render_status']+' · '+str(r.get('failure') or ''))+'</p>')
                    if r.get('render_folder'):parts.append('<img loading="lazy" src="'+url(Path(r['render_folder'])/'render/GeneratedScreen.png')+'">')
                    parts.append('</div>')
            parts.append('</details>')
        parts.append('</details>')
    (OUT/'index.html').write_text(''.join(parts));print('REPORT',report['status'],'new_calls',len(starts),'metric_pending',sum(r['measurement_status']=='pending' for r in rows),flush=True)


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--measure',action='store_true');args=a.parse_args()
    OUT.mkdir(exist_ok=True)
    with (OUT/'report.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);main(args.measure)
