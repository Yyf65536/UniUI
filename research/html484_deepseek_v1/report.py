"""Append-only fourteen-metric batches for the DeepSeek HTML-only all484 run."""
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import quote
import argparse,fcntl,html,json,math,os,statistics,subprocess,sys
import numpy as np
from viewport_v4.common import ROOT,read,save,sha
from paper_pipeline_html_v1.generation_summary import LOWER

OUT=ROOT/'outputs/html484-deepseek-v1-20261111'
OLD=ROOT/'outputs/html50-deepseek-v2-20261111'
MODEL='deepseek-v4.1-flash'
ARMS={'image_only':'纯图片 Direct','raw_perception':'原始 OCR/UIED Direct',
      'raw_perception_feedback':'原始识别 + 一轮反馈','raw_perception_budget':'原始识别 + 固定调用上限反馈',
      'no_visual_feedback':'完整方法去视觉反馈','model_feedback':'DSL 模型反馈后（阶段诊断）','full':'完整流程'}
FOLDERS={'no_visual_feedback':'raw','model_feedback':'generated'}
REPORT=OUT/'report'


def inventory(pages):
    rows=[]
    for page in pages:
        for arm in ARMS:
            f=OUT/MODEL/f'page-{page}'/FOLDERS.get(arm,arm)/'RESULT.json'
            overlay=OUT/'receipt-overlays'/f'page-{page}'/arm/'RESULT.json'
            if overlay.exists():f=overlay
            r=read(f) if f.exists() else dict(status='not_run_or_in_progress')
            rows.append(dict(model=MODEL,page=page,arm=arm,render_status=r['status'],result_file=str(f),
                result_sha256=sha(f) if f.exists() else None,render_folder=r.get('folder') if r['status']=='rendered' else None,
                failure=r.get('reason'),generation_ssim=r.get('ssim'),protocol_complete=f.exists(),
                correction_status=r.get('correction_status'),correction_error=r.get('correction_error'),fallback_to=r.get('fallback_to')))
    return rows


def pixel_key(row,sources):
    return (sources[row['page']]['receipt']['reference_sha256'],sha(Path(row['render_folder'])/'render/GeneratedScreen.png'))


def cache(sources):
    result={}
    for f in sorted((OLD/'report').glob('metric-batch-*/RESULTS.json'))+sorted(REPORT.glob('metric-batch-*/RESULTS.json')):
        for row in read(f)['rows']:
            if row.get('metrics'):
                key=pixel_key(row,sources);assert key[1]==row['image_sha256'];result[key]=dict(row,metric_result_file=str(f))
    return result


def accounting():
    files=[OLD/'ALL_REQUESTS.jsonl',OUT/'ALL_REQUESTS.jsonl'];events=[json.loads(s) for f in files if f.exists() for s in f.read_text().splitlines()]
    started={e['request_id']:e for e in events if e['event']=='started'}
    ended={e['request_id']:e for e in events if e['event'] in ['completed','failed']}
    assert set(ended)<=set(started)
    closed=list(ended.values());known=[e for e in closed if isinstance(e.get('usage'),dict)]
    def token(e,key,fallback):return (e.get('usage') or {}).get(key,(e.get('usage') or {}).get(fallback))
    totals={k:sum(token(e,k,alt) or 0 for e in known) for k,alt in [('input_tokens','prompt_tokens'),('output_tokens','completion_tokens')]}
    records=[]
    for e in started.values():
        t=ended.get(e['request_id'],{});records.append(dict(e,terminal=t.get('event'),outcome=t.get('outcome'),usage=t.get('usage'),wall_seconds=t.get('wall_seconds')))
    return dict(physical_calls=len(started),logical_calls=len({(e['client_folder'],e['logical_call']) for e in started.values()}),
        outcomes=dict(Counter(e['outcome'] for e in closed)),inflight_or_unknown=sorted(set(started)-set(ended)),
        known_token_totals=totals,closed_calls_without_usage=sum(not isinstance(e.get('usage'),dict) for e in closed),
        billed_cost_usd=None,unknown_fees_retained=True,records=records,
        interpretation='Unique physical requests across all stages; intermediate ablations share recorded trajectories. Do not sum overlapping arm costs as independent experiments.')


def cumulative_calls(records,page,arm):
    def belongs(e):
        if f'/page-{page}/' not in e['client_folder']:return False
        folder=Path(e['client_folder']).name;logical=e['logical_call']
        if arm=='image_only':return folder=='image_only'
        if arm.startswith('raw_perception'):
            if folder=='raw_perception':return True
            return folder=='raw_perception_budget' and (arm=='raw_perception_budget' or arm=='raw_perception_feedback' and logical==f'p{page}-raw-feedback1')
        if folder=='shallow':return True
        if '/groups/' not in e['client_folder']:return False
        return arm!='no_visual_feedback' or '-geometry-' not in logical
    return [e for e in records if belongs(e)]


def validation_audit():
    root=OUT/MODEL
    shallow=[dict(read(f),file=str(f)) for f in root.glob('page-*/shallow/RESULT.json')]
    first=[dict(read(f),file=str(f)) for f in root.glob('page-*/groups/*/FIRST.json')]
    final=[dict(read(f),file=str(f)) for f in root.glob('page-*/groups/*/FINAL.json')]
    corrections=[dict(read(f),file=str(f)) for f in root.glob('page-*/raw_perception_budget/round-*/RESULT.json')]
    failed=[r for r in corrections if r.get('correction_status')=='failed']
    return dict(shallow_observed=len(shallow),shallow_statuses=dict(Counter(r['status'] for r in shallow)),
        local_observed=len(first),local_statuses=dict(Counter(r['status'] for r in first)),
        local_first_valid=sum(r.get('attempt')==1 for r in first),local_valid_after_structural_correction=sum(r.get('attempt')==2 for r in first),
        model_visual_attempted=sum(bool(r.get('correction_attempted')) for r in final),model_visual_valid=sum(r.get('correction_valid') is True for r in final),
        model_visual_failures=[{k:r.get(k) for k in ['file','correction_valid','correction_error']} for r in final if r.get('correction_attempted') and r.get('correction_valid') is not True],
        raw_control_revision_results=len(corrections),raw_control_invalid_revisions=len(failed),
        raw_control_revision_failures=[{k:r.get(k) for k in ['file','correction_error','fallback_to']} for r in failed],
        failure_interpretation='Final render success may retain a last valid predecessor after a failed visual revision. Every such revision is counted here; failed transport calls are in the request ledger.')


def paired(left,right):
    result={}
    names=sorted({k for r in [*left.values(),*right.values()] for k in (r.get('metrics') or {})})
    for metric in names:
        def val(t,p):return (t[p].get('metrics') or {}).get(metric)
        pages=[p for p in left.keys()&right.keys() if all(isinstance(val(t,p),(int,float)) and math.isfinite(val(t,p)) for t in [left,right])]
        pages.sort(key=int)
        if not pages:continue
        a=np.array([val(left,p) for p in pages]);b=np.array([val(right,p) for p in pages]);d=a-b;direction=-1 if metric in LOWER else 1
        boot=d[np.random.default_rng(20261111).integers(0,len(d),(20000,len(d)))].mean(axis=1)
        result[metric]=dict(n=len(pages),pages=pages,candidate=float(a.mean()),comparator=float(b.mean()),delta=float(d.mean()),
            wins=int((d*direction>1e-10).sum()),losses=int((d*direction < -1e-10).sum()),ties=int((abs(d)<=1e-10).sum()),
            paired_bootstrap_95=np.quantile(boot,[.025,.975]).tolist(),bootstrap_seed=20261111)
    return result


def write_html(data):
    esc=html.escape
    metrics=sorted({k for v in data['arms'].values() for k in v['means']})
    selected=['ssim_gray_fullframe_v1','ms_ssim_rgb','lpips_alex_v01','character_multiset_f1','text_box_iou_coverage']
    def fmt(v):return f'{v:.4f}' if isinstance(v,(int,float)) else '—'
    def table(names):
        header='<tr><th>实验</th><th>成功 / 计划</th><th>已测量</th>'+''.join(f'<th>{esc(n)}</th>' for n in names)+'</tr>'
        rows=[]
        for arm,title in ARMS.items():
            if arm in ['raw_perception_feedback','model_feedback']:continue
            r=data['arms'][arm];rows.append('<tr>'+f'<td>{esc(title)}</td><td>{r["success"]} / {r["planned"]}</td><td>{r["measured"]}</td>'+''.join(f'<td>{fmt(r["means"].get(n))}</td>' for n in names)+'</tr>')
        return '<div class="scroll"><table>'+header+''.join(rows)+'</table></div>'
    gallery=[]
    for page in data['pages']:
        source=data['sources'][page]['receipt']['reference']
        def pic(path,title):
            url=quote(os.path.relpath(path,REPORT),safe='/')
            return f'<figure><figcaption>{esc(title)}</figcaption><a href="{url}"><img loading="lazy" src="{url}" alt="{esc(title)}"></a></figure>'
        panels=[pic(source,'原图 '+page)]
        for row in data['rows']:
            if row['page']!=page:continue
            if row['render_folder']:panels.append(pic(str(Path(row['render_folder'])/'render/GeneratedScreen.png'),ARMS[row['arm']]))
            else:panels.append(f'<figure><figcaption>{esc(ARMS[row["arm"]])}</figcaption><p>{esc(row["render_status"])}</p><small>{esc(str(row.get("failure") or ""))}</small></figure>')
        gallery.append(f'<details><summary>页面 {page}</summary><div class="gallery">'+''.join(panels)+'</div></details>')
    a=data['accounting'];body=f'''<!doctype html><html lang="zh"><meta charset="utf-8"><title>DeepSeek 全484张 · HTML实验</title><style>
body{{font:15px system-ui;margin:24px;color:#19212d;background:#f7f8fb}}h1{{font-size:24px}}p{{max-width:1100px;line-height:1.65}}table{{border-collapse:collapse;background:white;font-variant-numeric:tabular-nums}}td,th{{border:1px solid #d5dce5;padding:9px;text-align:right;white-space:nowrap}}td:first-child,th:first-child{{text-align:left}}.scroll{{overflow:auto;margin:20px 0}}details{{margin:16px 0}}summary{{cursor:pointer;font-weight:600}}.gallery{{display:flex;gap:18px;overflow:auto}}figure{{flex:0 0 300px;margin:14px 0;background:white;padding:8px}}figcaption{{margin-bottom:10px}}img{{width:100%;height:auto}}small{{overflow-wrap:anywhere}}</style>
<h1>DeepSeek · 原数据集全部484张</h1><p>状态：{esc(data['status'])}。只统计 DeepSeek。固定数字文件名顺序；明确复用已完成50张，新增434张。属于扩大的评估集，不称为未见测试集。仅评估HTML，RN属于Mobile。</p>
<p>普通 Direct 为一次生成；预算对照沿用原有提示，按预先固定的 2×分组数调用上限反馈。完整流程的浅层规划另计，因此不能称为总 token 或费用完全相等。无反馈和模型反馈行是同一完整轨迹中的预先规定阶段，并非独立重复采样。</p>
<p>质量均值只对已有有效测量计算，成功率以全部484张为分母；未完成、失败和 OCR 测量异常均保留。中途均值不能当作最终收益。全部失败与14项指标见 <a href="CURRENT.json">JSON</a>。</p>
<p>实际物理请求 {a['physical_calls']}；逻辑调用 {a['logical_calls']}；未闭合 {len(a['inflight_or_unknown'])}；已闭合但无 usage {a['closed_calls_without_usage']}。费用尚无账单证据。</p>
{table(selected)}<details><summary>展开全部14指标</summary>{table(metrics)}</details>
<h2>固定页面逐图审查</h2>{''.join(gallery)}</html>'''
    (REPORT/'index.html').write_text(body)


def run(measure):
    REPORT.mkdir(exist_ok=True)
    with (REPORT/'report.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        p=read(OUT/'REPORT_PROTOCOL.json');cases=read(p['sources']);sources={k:v['entry'] for k,v in cases.items()}
        sf=REPORT/'SOURCES_FOR_EVALUATION.json'
        if sf.exists():assert read(sf)==sources
        else:save(sf,sources)
        rows=inventory(p['pages']);measured=cache(sources);pending={}
        for row in rows:
            if row['render_folder']:
                key=pixel_key(row,sources)
                if key not in measured:pending.setdefault(key,row)
        if measure and pending:
            index=1
            while (REPORT/f'metric-batch-{index:03d}').exists():index+=1
            mf=REPORT/f'METRIC_INPUT_{index:03d}.json';save(mf,dict(rows=list(pending.values()),sources=str(sf)))
            subprocess.run([sys.executable,str(ROOT/'outputs/html-paper-v1-matched-metrics-20261109/measure_html.py'),str(mf),str(REPORT/f'metric-batch-{index:03d}')],cwd=ROOT,check=True)
            measured=cache(sources)
        for row in rows:
            known=measured.get(pixel_key(row,sources)) if row['render_folder'] else None
            row.update(metrics=known['metrics'] if known else None,measurement_status=known['measurement_status'] if known else 'pending' if row['render_folder'] else 'unavailable_no_render',
                metric_result_file=known.get('metric_result_file') if known else None)
        calls=accounting();arms={};byarm=lambda a:{r['page']:r for r in rows if r['arm']==a}
        for arm in ARMS:
            subset=list(byarm(arm).values());names={k for r in subset for k in (r.get('metrics') or {})};means={};counts={}
            for metric in names:
                vals=[r['metrics'][metric] for r in subset if isinstance((r.get('metrics') or {}).get(metric),(int,float)) and math.isfinite(r['metrics'][metric])]
                if vals:means[metric]=statistics.mean(vals);counts[metric]=len(vals)
            records=[e for page in p['pages'] for e in cumulative_calls(calls['records'],page,arm)]
            def tokens(e,k,other):return (e.get('usage') or {}).get(k,(e.get('usage') or {}).get(other)) or 0
            arms[arm]=dict(planned=len(p['pages']),success=sum(r['render_status']=='rendered' for r in subset),statuses=dict(Counter(r['render_status'] for r in subset)),
                measured=sum(r['metrics'] is not None for r in subset),means=means,metric_denominators=counts,
                cumulative_physical_calls=len(records),cumulative_logical_calls=len({(e['client_folder'],e['logical_call']) for e in records}),
                cumulative_known_input_tokens=sum(tokens(e,'input_tokens','prompt_tokens') for e in records),cumulative_known_output_tokens=sum(tokens(e,'output_tokens','completion_tokens') for e in records),
                cumulative_closed_calls_without_usage=sum(e['terminal'] is not None and not isinstance(e.get('usage'),dict) for e in records),
                full_minus_arm=paired(byarm('full'),byarm(arm)) if arm!='full' else None)
        data=dict(status='complete' if all(r['protocol_complete'] for r in rows) and not calls['inflight_or_unknown'] and all(r['metrics'] is not None or not r['render_folder'] for r in rows) else 'partial',
            created_utc=datetime.now(timezone.utc).isoformat(),models=[MODEL],pages=p['pages'],sources=sources,rows=rows,arms=arms,accounting=calls,validation=validation_audit(),
            protocol=str(OUT/'REPORT_PROTOCOL.json'),protocol_sha256=sha(OUT/'REPORT_PROTOCOL.json'),report_code_sha256=sha(__file__),
            limitations=['Expanded development cohort, not heldout.','HTML only: RN checks belong to Mobile and are excluded from this experiment.','All source recovery and normalization are recorded before generation; old20 stays separate. First50 is reused with original provenance; fresh434 uses identical HTML method and controls.','No isolated DSL-only causal claim from full versus raw Direct.'])
        current=REPORT/'CURRENT.json'
        if current.exists():
            snapshots=REPORT/'snapshots';snapshots.mkdir(exist_ok=True);dest=snapshots/(sha(current)+'.json')
            if not dest.exists():dest.write_bytes(current.read_bytes())
        save(current,data);write_html(data)
        print(json.dumps(dict(status=data['status'],arms={k:{n:v[n] for n in ['success','planned','measured']} for k,v in arms.items()},physical_calls=calls['physical_calls'],inflight=len(calls['inflight_or_unknown'])),ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--measure',action='store_true');args=parser.parse_args();run(args.measure)
