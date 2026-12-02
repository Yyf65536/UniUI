"""Independent arithmetic and ledger checks; no quality-based selection."""
import collections,math,statistics
from pathlib import Path
from .common import ROOT,N,MODEL,read,save,sha,now
from .data import ARMS

def finish():
    protocol=read(N/'PROTOCOL.json')
    assert sha(N/'PROTOCOL.json')==read(N/'PROTOCOL_BINDING.json')['sha256']
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items()),'FROZEN_INPUT_OR_IMPLEMENTATION_DRIFT'
    rows=read(N/'MATRIX.json');assert len(rows)==100
    assert {(r['page'],r['arm']) for r in rows}=={(p,a) for p in protocol['pages'] for a in ARMS}
    assert all(r['status'] in ('success','failed') for r in rows)
    events=[__import__('json').loads(line) for line in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()]
    starts={e['request_id']:e for e in events if e['event']=='started'}
    ends=[e for e in events if e['event'] in ('completed','failed')]
    assert len(starts)==len(ends)==len({e['request_id'] for e in ends}) and set(starts)=={e['request_id'] for e in ends}
    assert len(starts)<=protocol['physical_cap']
    assert all(e.get('response_model')=='deepseek-flash' for e in ends if e.get('outcome')=='success')
    assert all(e.get('provider')=='deepseek_official' and e.get('endpoint')=='https://api.deepseek.com/chat/completions' for e in starts.values())
    for row in rows:
        if row['status']=='failed':assert row['render_folder'] is None and row['metrics'] is None
        else:
            cap=read(Path(row['render_folder'])/'render/GeneratedScreen.json')
            assert cap['typechecked'] and not cap['pageErrors']
    manifest=N/'METRIC_MANIFEST.json'
    if not manifest.exists():save(manifest,dict(sources=str(N/'SOURCES.json'),rows=rows))
    if not (N/'metrics/RESULTS.json').exists():
        from paper_pipeline_v1_1.metrics import run
        run(manifest,N/'metrics')
    result=read(N/'metrics/RESULTS.json');scored=result['rows'];assert len(scored)==100
    metrics=read(ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json')['metrics']
    index={(r['page'],r['arm']):r for r in scored}
    common=[p for p in protocol['pages'] if all(index[p,a]['status']=='success' for a in ARMS)]
    def means(items):
        return {k:dict(n=len(v:=[r['metrics'][k] for r in items if r.get('metrics') and type(r['metrics'].get(k)) in (int,float) and math.isfinite(r['metrics'][k])]),mean=statistics.fmean(v) if v else None) for k in metrics}
    arms={}
    for a in ARMS:
        items=[r for r in scored if r['arm']==a];good=[r for r in items if r['status']=='success']
        assert len(items)==20
        assert all(r['metrics'] is None for r in items if r['status']=='failed')
        assert all(len(r['metrics'])==14 and set(r['metrics'])==set(metrics) for r in good)
        arms[a]=dict(success=len(good),denominator=20,success_rate=len(good)/20,first_generation_success=sum(r['first_generation_success'] is True for r in items),own_success=means(good),common_success=means([index[p,a] for p in common]))
    pairs={}
    for a in ARMS[:-1]:
        pages=[p for p in protocol['pages'] if all(index[p,b]['status']=='success' for b in ('full',a))]
        pairs[a]=dict(pages=pages,n=len(pages),full=means([index[p,'full'] for p in pages]),comparison=means([index[p,a] for p in pages]))
    accounting=dict(physical_requests=len(starts),logical_calls=len({(e['client_folder'],e['logical_call']) for e in starts.values()}),source_physical=sum('-source-' in e['logical_call'] for e in starts.values()),terminal_outcomes=dict(collections.Counter(e.get('outcome') for e in ends)),unknown_usage_requests=sum(e.get('usage') is None for e in ends),amount_usd=None,closed=True)
    summary=dict(model=MODEL,wire_model='deepseek-flash',arms=arms,common_pages=common,common_n=len(common),paired_full=pairs,accounting=accounting,metrics=list(metrics),created=now(),historical_results_unchanged=True,no_composite=True,no_manual_visual_acceptance_claim=True)
    save(N/'SUMMARY.json',summary)
    def value(v):return 'null' if v is None else f'{v:.5f}'
    lines=['# 新英文 Mobile 固定20张：同模型五组实验','',f'模型：{MODEL}；官方返回别名 deepseek-flash。每组分母20；五组共同成功 n={len(common)}。','', '|组别|首次生成成功|最终可评测|自身成功 SSIM / n|共同集 SSIM / n|','|---|---:|---:|---:|---:|']
    for a,s in arms.items():
        own=s['own_success']['ssim_rgb_fullframe_v1'];shared=s['common_success']['ssim_rgb_fullframe_v1']
        lines.append(f"|{a}|{s['first_generation_success']}/20|{s['success']}/20|{value(own['mean'])} / {own['n']}|{value(shared['mean'])} / {shared['n']}|")
    lines+=['','首次生成成功不包含结构纠错；length 预算恢复单列于账本。可评测表示类型检查与截图完成，不等于边界/语义/视觉验收。系统状态栏在生成前按源图冻结裁剪；参考图和输出同尺寸，不做生成后对齐或遮罩。图标精确身份不评价，位置及占位保留。','', '## 全部14指标均值（自身成功集；每格均值 / 有效n）','', '|指标|'+'|'.join(ARMS)+'|','|---|'+'---:|'*len(ARMS)]
    for k in metrics:lines.append('|'+k+'|'+'|'.join(value(arms[a]['own_success'][k]['mean'])+' / '+str(arms[a]['own_success'][k]['n']) for a in ARMS)+'|')
    lines+=['','## 全部14指标均值（五组共同成功集）','', '|指标|'+'|'.join(ARMS)+'|','|---|'+'---:|'*len(ARMS)]
    for k in metrics:lines.append('|'+k+'|'+'|'.join(value(arms[a]['common_success'][k]['mean'])+' / '+str(arms[a]['common_success'][k]['n']) for a in ARMS)+'|')
    lines+=['',f"账本：{len(starts)} 次物理请求，全部闭合；上游分组成本独立列入 SUMMARY.json。金额未估算。",'', '[100行完整结果](metrics/RESULTS.json)；[协议](PROTOCOL.json)；[逐图视口裁剪](COHORT.json)。','', '同模型对比，GUIGroup 为借用上游。raw_perception_budget 仅提供逻辑调用上限对照，不代表同 token 或同成本。没有人工逐图验收、独立控件语义标注或原生设备测试；不作单一 DSL 因果归因。']
    (N/'SUMMARY.md').write_text('\n'.join(lines)+'\n')
    save(N/'AUDIT.json',dict(rows=100,metrics=14,ledger_closed=True,input_and_implementation_hashes_verified=len(protocol['input_bindings']),all_success_typechecked=True,no_page_errors=True,common_set_arithmetic_recomputed=True,created=now()))
    save(N/'PROGRESS.json',dict(status='complete',pid=None,closed_rows=100,updated=now()))

if __name__=='__main__':finish()
