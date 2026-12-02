"""Separate repeated-sampling results and fixed-sequence budget curves."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
import argparse,html,json,statistics,subprocess,sys
from viewport_v4.common import ROOT,read,save,sha
from .ablation_report_v1 import load_metric_cache,reuse_identical_pixels,deduplicate_pending_pixels,CONTROLS,OUT
from .ablation_controls_v2 import PILOT
from .image_only_baseline_v1 import MODELS

def repeat_rows():
    rows=[];raw=read(CONTROLS/'PRIOR_MAPPING.json')['raw_perception']
    for rep in [1,2,3]:
        root=ROOT/'outputs/html20-ablation-repeats-v1-20261110'/f'repeat-{rep}'
        factor=ROOT/'outputs/html20-ablation-g1c1-v2-20261110' if rep==1 else root/'factorial'
        for model in MODELS:
            for page in PILOT:
                for arm in ['raw','generated','full','direct_initial','direct_groups','raw_perception']:
                    file=Path(raw[model][page]['result_file']) if rep==1 and arm=='raw_perception' else root/'raw'/model/f'page-{page}/RESULT.json' if arm=='raw_perception' else factor/model/arm/f'page-{page}/RESULT.json'
                    r=read(file) if file.exists() else dict(status='not_run')
                    interrupted=[]
                    if (OUT/'FUNDING_BLOCKER.json').exists() and model in read(OUT/'FUNDING_BLOCKER.json')['models'] and rep>1 and arm!='raw_perception':
                        representation='html' if arm.startswith('direct_') else 'dsl'
                        phase='FIRST' if arm in ['raw','direct_initial'] else 'FINAL'
                        for f in (factor/model/'groups'/page/representation).glob('*/'+phase+'.json'):
                            value=read(f)
                            if any(str(value.get(k,'')).startswith('StopRun:') for k in ['reason','correction_error']):interrupted.append(str(f))
                    rows.append(dict(repeat=rep,model=model,page=page,arm=arm,result_file=str(file),result_sha256=sha(file) if file.exists() else None,
                        render_status='suspended_funding' if interrupted else r['status'],observed_render_status=r['status'],funding_interruption_records=interrupted,
                        render_folder=r.get('folder') if r['status']=='rendered' else None,failure=r.get('reason')))
    return rows

def repeated(measure):
    rows=repeat_rows();cache=load_metric_cache();reuse_identical_pixels(rows,cache)
    for f in OUT.glob('repeat-metric-batch-*/RESULTS.json'):
        for r in read(f)['rows']:
            if r.get('metrics') is not None:cache[r['result_sha256']]=r
    pending=deduplicate_pending_pixels(list({r['result_sha256']:r for r in rows if r['render_status']=='rendered' and r['result_sha256'] not in cache}.values()))
    if measure and pending:
        i=1
        while (OUT/f'repeat-metric-batch-{i:03d}').exists():i+=1
        file=OUT/f'REPEAT_METRIC_INPUT_{i:03d}.json';save(file,dict(rows=pending,sources=str(CONTROLS/'SOURCES.json')))
        target=OUT/f'repeat-metric-batch-{i:03d}'
        subprocess.run([sys.executable,str(ROOT/'outputs/html-paper-v1-matched-metrics-20261109/measure_html.py'),str(file),str(target)],cwd=ROOT,check=True)
        cache=load_metric_cache();reuse_identical_pixels(rows,cache)
    for r in rows:r['metrics']=cache.get(r['result_sha256'],{}).get('metrics') if r['render_status']=='rendered' else None
    summaries=[]
    for model in MODELS:
        for arm in dict.fromkeys(r['arm'] for r in rows):
            for page in PILOT:
                selected=[r for r in rows if (r['model'],r['arm'],r['page'])==(model,arm,page)]
                metrics={}
                for key in sorted({k for r in selected for k in (r['metrics'] or {})}):
                    values=[r['metrics'][key] for r in selected if r['metrics'] is not None and isinstance(r['metrics'].get(key),(int,float))]
                    metrics[key]=dict(n=len(values),mean=statistics.mean(values) if values else None,sample_sd=statistics.stdev(values) if len(values)>1 else None,minimum=min(values) if values else None,maximum=max(values) if values else None)
                summaries.append(dict(model=model,arm=arm,page=page,planned=3,statuses=dict(Counter(r['render_status'] for r in selected)),metrics=metrics))
    report=dict(updated_utc=datetime.now(timezone.utc).isoformat(),status='complete' if all(r['render_status'] not in ['not_run','suspended_funding'] and (r['render_status']!='rendered' or r['metrics']) for r in rows) else 'blocked_api_balance' if any(r['render_status']=='suspended_funding' for r in rows) else 'in_progress',rows=rows,summaries=summaries,pool_with_twenty=False,selection='All three predetermined repeats retained; sample standard deviation calculated within each page/model/arm. No best-of selection or imputed failures. Provider-interrupted valid predecessors are retained but excluded as unfinished protocol endpoints.')
    save(OUT/'REPEATED_SAMPLING.json',report);return report

def ledger(folder):
    events=[json.loads(s) for f in folder.rglob('requests.jsonl') for s in f.read_text().splitlines()]
    starts={e['request_id']:e for e in events if e['event']=='started'}
    terminals={e['request_id']:e for e in events if e['event'] in ['completed','failed']}
    return {key:dict(start=start,terminal=terminals.get(key)) for key,start in starts.items()}

def usage(records):
    values=list(records.values());ended=[v['terminal'] for v in values if v['terminal']]
    known=[e['usage'] for e in ended if isinstance(e.get('usage'),dict)]
    return dict(physical_calls=len(values),terminal_calls=len(ended),input_tokens=sum(u.get('input_tokens',u.get('prompt_tokens',0)) or 0 for u in known),output_tokens=sum(u.get('output_tokens',u.get('completion_tokens',0)) or 0 for u in known),unknown_usage_attempts=len(values)-len(known),attempt_seconds=sum(e.get('wall_seconds',0) for e in ended),billed_cost_usd=None)

def curves():
    mapping=read(CONTROLS/'PRIOR_MAPPING.json');sources=read(CONTROLS/'SOURCES.json');budget=ROOT/'outputs/html20-ablation-budget-v1-20261110';points=[]
    for m in MODELS:
        for page in sources:
            for arm in ['image_only','raw_perception']:
                initial=Path(mapping[arm][m][page]['result_file']);records=ledger(initial.parent)
                if arm=='image_only' and m.startswith('deepseek') and page=='1215':
                    old=read(ROOT/'outputs/html20-image-only-full20-20261110/PROTOCOL.json')['result_mapping'][m][page]
                    records.update(ledger(Path(old['result_file']).parent))
                maxcalls=2*len(sources[page]['preflight']['groups'])
                for call in range(1,maxcalls+1):
                    if call==1:file=initial
                    elif call==2:
                        folder=CONTROLS/m/(arm+'_feedback')/f'page-{page}';file=folder/'RESULT.json';records.update(ledger(folder))
                    else:
                        folder=budget/m/(arm+'_budget')/f'page-{page}';file=folder/f'round-{call-1}/RESULT.json'
                        roundkey=f'p{page}-{arm}-feedback{call-1}'
                        records.update({k:v for k,v in ledger(folder).items() if v['start']['logical_call']==roundkey})
                    if not file.exists():break
                    r=read(file);points.append(dict(model=m,page=page,arm=arm,total_logical_calls=call,planned_call_ceiling=maxcalls,status=r['status'],ssim_gray_fullframe_v1=r.get('ssim'),result_file=str(file),result_sha256=sha(file),correction_status=r.get('correction_status'),usage=usage(records)))
    report=dict(updated_utc=datetime.now(timezone.utc).isoformat(),points=points,selection='Fixed-order latest valid output after each call; no score-based selection. Intermediate curve uses SSIM only; endpoint table includes all14 metrics.',budget='Downstream generation/correction call ceiling matched to full method at2*N_groups; actual tokens, retries and time differ. Cached upstream perception preparation costs not equalized.',unknown_cost_not_zero=True)
    save(OUT/'BUDGET_CURVES.json',report);return report

def main(measure):
    rep=repeated(measure);curve=curves();e=html.escape
    parts=['<!doctype html><meta charset="utf-8"><title>HTML20 重复实验与预算曲线</title><style>body{font:14px system-ui;margin:28px}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:7px}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>重复采样与预算对照</h1><a href="index.html">返回完整结果</a><p>预先固定的3页，每页每模型3次采样；单独列出，不并入20页均值。失败保留。</p><table><tr><th>模型</th><th>实验</th><th>页面</th><th>状态</th><th>SSIM mean ± sample SD (n)</th></tr>']
    for r in rep['summaries']:
        s=r['metrics'].get('ssim_gray_fullframe_v1',{});v='—' if not s else f"{s['mean']:.4f} ± "+('—' if s['sample_sd'] is None else f"{s['sample_sd']:.4f}")+f" ({s['n']})"
        parts.append('<tr>'+''.join('<td>'+e(str(x))+'</td>' for x in [r['model'],r['arm'],r['page'],r['statuses'],v])+'</tr>')
    parts.append('</table><h2>固定顺序预算轨迹</h2><p>每个终点按最后有效稿计算；中间轨迹只展示SSIM。实际tokens与调用数均保留，费用未知不计为零。</p>')
    for m in MODELS:
        for p in PILOT:
            parts.append('<details><summary>'+e(m+' page '+p)+'</summary><pre>'+e(json.dumps([r for r in curve['points'] if r['model']==m and r['page']==p],ensure_ascii=False,indent=2))+'</pre></details>')
    (OUT/'auxiliary.html').write_text(''.join(parts));print('AUXILIARY',rep['status'],len(curve['points']),'budget_points',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--measure',action='store_true');a=p.parse_args();main(a.measure)
