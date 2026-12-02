"""All fixed pages and fourteen metrics, with prospective expansion decision."""
import sys,json,math,statistics,collections
from pathlib import Path
from mobile_en20_v2.common import ROOT,MODEL,read,save,sha,now
from mobile_en20_v2.data import ARMS

def finish(root):
    root=Path(root);p=read(root/'PROTOCOL.json');pages=p['pages'];rows=read(root/'MATRIX.json')
    assert sha(root/'PROTOCOL.json')==read(root/'PROTOCOL_BINDING.json')['sha256']
    assert all(sha(f)==h for f,h in p['input_bindings'].items()),'FROZEN_INPUT_DRIFT'
    assert len(rows)==len(pages)*len(ARMS) and {(r['page'],r['arm']) for r in rows}=={(x,a) for x in pages for a in ARMS}
    assert all(r['status'] in ('success','failed') for r in rows)
    events=[json.loads(x) for x in (root/'ALL_REQUESTS.jsonl').read_text().splitlines()]
    starts=[e for e in events if e['event']=='started'];ends=[e for e in events if e['event'] in ('completed','failed')]
    assert len(starts)==len(ends)==len({e['request_id'] for e in ends})
    assert {e['request_id'] for e in starts}=={e['request_id'] for e in ends}
    assert len(starts)<=p['physical_cap']
    assert all(e.get('response_model')=='deepseek-flash' for e in ends if e['outcome']=='success')
    from datetime import datetime
    end=datetime.fromisoformat(p['deadline'])
    assert all(datetime.fromisoformat(e['timestamp_utc'])<end for e in starts+ends),'REQUEST_OUTSIDE_WINDOW'
    for r in rows:
        if r['status']=='failed':assert r['render_folder'] is None and r['metrics'] is None
        else:
            d=read(Path(r['render_folder'])/'render/GeneratedScreen.json')
            assert d['typechecked'] and not d['pageErrors'] and [d['width'],d['height']]==[375,642]
    manifest=root/'METRIC_MANIFEST.json'
    if not manifest.exists():save(manifest,dict(sources=str(root/'SOURCES.json'),rows=rows))
    if not (root/'metrics/RESULTS.json').exists():
        from paper_pipeline_v1_1.metrics import run
        run(manifest,root/'metrics')
    scored=read(root/'metrics/RESULTS.json')['rows'];metrics=read(ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json')['metrics']
    idx={(r['page'],r['arm']):r for r in scored}
    common=[x for x in pages if all(idx[x,a]['status']=='success' for a in ARMS)]
    def means(rs):
        return {k:dict(n=len(v:=[r['metrics'][k] for r in rs if r.get('metrics') and type(r['metrics'].get(k)) in (int,float) and math.isfinite(r['metrics'][k])]),mean=statistics.fmean(v) if v else None) for k in metrics}
    arms={a:dict(success=sum(idx[x,a]['status']=='success' for x in pages),denominator=len(pages),
        first_generation_success=sum(idx[x,a]['first_generation_success'] is True for x in pages),
        own_success=means([idx[x,a] for x in pages]),common_success=means([idx[x,a] for x in common])) for a in ARMS}
    pairs={}
    for a in ARMS[:-1]:
        ps=[x for x in pages if all(idx[x,b]['status']=='success' for b in ('full',a))]
        pairs[a]=dict(pages=ps,n=len(ps),full=means([idx[x,'full'] for x in ps]),comparison=means([idx[x,a] for x in ps]))
    summary=dict(model=MODEL,method=p['method_version'],arms=arms,common_pages=common,common_n=len(common),paired_full=pairs,
        accounting=dict(physical_requests=len(starts),logical_calls=len({(e['client_folder'],e['logical_call']) for e in starts}),
            length_escalations=sum(e['event']=='length_escalation' for e in events),terminal_outcomes=dict(collections.Counter(e['outcome'] for e in ends)),closed=True),
        accepted_patches=sum(idx[x,'full'].get('feedback',{}).get('feedback_accepted',False) for x in pages),
        metrics=list(metrics),historical_results_unchanged=True,created=now())
    save(root/'SUMMARY.json',summary)
    checks={};gate=p['prospective_expansion_gate'];pair=pairs['no_visual_feedback']
    checks['final_success']=arms['full']['success']>=gate['min_final_success']
    checks['first_success']=arms['full']['first_generation_success']>=gate['min_first_success']
    checks['feedback_pair_n']=pair['n']>=gate['min_final_success']
    limits=[('ssim_rgb_fullframe_v1','ssim_min_delta',True),('lpips_alex_v01','lpips_max_delta',False),('text_box_iou_coverage','text_iou_min_delta',True),('matched_center_distance_diagonal','center_distance_max_delta',False)]
    deltas={}
    for metric,key,positive in limits:
        a,b=pair['full'][metric]['mean'],pair['comparison'][metric]['mean'];d=None if a is None or b is None else a-b;deltas[metric]=d
        checks[key]=d is not None and (d>=gate['full_minus_no_feedback_paired'][key] if positive else d<=gate['full_minus_no_feedback_paired'][key])
    for a in gate['require_positive_paired_ssim_against']:
        q=pairs[a];m='ssim_rgb_fullframe_v1'
        checks[a]=q['n']>=gate['min_comparison_pairs'] and q['full'][m]['mean']>q['comparison'][m]['mean']
    good=all(checks.values());save(root/'EXPANSION_DECISION.json',dict(expand_to85=good,checks=checks,paired_feedback_deltas=deltas,predeclared_gate=gate,quality_rerolls=0,created=now()))
    if good:save(root/'METHOD_V2_FREEZE.json',dict(method='mobile-feedback-v2',protocol=str(root/'PROTOCOL.json'),protocol_sha256=sha(root/'PROTOCOL.json'),implementation={str(f):sha(f) for f in (ROOT/'research/mobile_feedback_v2_format').glob('*.py')},pilot_caveat='development pilot used for repair and expansion; not independent heldout confirmation',created=now()))
    fmt=lambda x:'null' if x is None else f'{x:.5f}'
    lines=['# Mobile反馈v2：固定20页前瞻验证','',f'模型 {MODEL}；共同成功 n={len(common)}。原实验成绩不变。','', '|组别|首次可评测|最终可评测|自身SSIM / n|共同集SSIM / n|','|---|---:|---:|---:|---:|']
    for a,v in arms.items():
        o,c=v['own_success']['ssim_rgb_fullframe_v1'],v['common_success']['ssim_rgb_fullframe_v1']
        lines.append(f"|{a}|{v['first_generation_success']}/{len(pages)}|{v['success']}/{len(pages)}|{fmt(o['mean'])} / {o['n']}|{fmt(c['mean'])} / {c['n']}|")
    for name in ('own_success','common_success'):
        lines+=['',f'## {name}：全部14指标','', '|指标|'+'|'.join(ARMS)+'|','|---|'+'---:|'*5]
        for k in metrics:lines.append('|'+k+'|'+'|'.join(fmt(arms[a][name][k]['mean'])+' / '+str(arms[a][name][k]['n']) for a in ARMS)+'|')
    lines+=['',f'扩展85页判定：{good}。见 EXPANSION_DECISION.json，门槛在首次请求前冻结。',
        '可评测表示类型检查与截图完成，不表示语义、边界或人工视觉验收。GUIGroup为借用上游；本批为开发验证，不称独立测试；不按图像分数挑选输出。',
        '[完整逐页结果](metrics/RESULTS.json)；[协议](PROTOCOL.json)；[审计](AUDIT.json)。']
    (root/'SUMMARY.md').write_text('\n'.join(lines)+'\n')
    save(root/'AUDIT.json',dict(rows=len(rows),metrics=14,ledger_closed=True,history_and_input_bindings=len(p['input_bindings']),all_success_typechecked=True,all_requests_before_cutoff=True,mean_arithmetic='fmean with explicit finite per-metric n',created=now()))
    save(root/'ACTIVE_HANDOFF.json',dict(status='complete',expand_to85=good,summary=str(root/'SUMMARY.json'),deadline=p['deadline'],updated=now()))

if __name__=='__main__':finish(sys.argv[1])
