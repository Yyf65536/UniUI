"""Independent closure checks for Terra58 physical ledger and all100 cells."""
import json
import math
from collections import Counter
from datetime import datetime
from itertools import product
from pathlib import Path
from statistics import fmean
from viewport_v4.common import ROOT,read,sha,now
from viewport_v4.compiler import compose
from viewport_v6.compiler import compile_rn
from .terra_study58_v2 import MODEL, ARMS, CAPS
from .terra_study58_recovery503 import N, TARGET, OLDN, verify
from .paper_feedback54_audit_v2 import LOWER, KEYS


def put(name,value):
    with (N/name).open('x') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)


def finite(v):return type(v) in (int,float) and math.isfinite(v)


def run():
    verify();protocol=read(N/'PROTOCOL.json');gen=read(N/'PROGRESS.json')
    assert gen['pid'] is None and gen['status']=='generation_complete_pending_review_render_metrics'
    assert read(N/'OFFLINE_PROGRESS.json')['status']=='renders_complete'
    ledger={};bindings={};ids=set()
    for arm in CAPS:
        events=[json.loads(l) for l in (N/arm/'requests.jsonl').read_text().splitlines()]
        starts={};ends={};attempts={};usage=Counter();statuses=Counter();models=Counter()
        for e in events:
            ident=e['request_id'];name=e['stage'];assert e['model']==MODEL
            if e['event']=='started':
                assert ident not in ids and starts.keys()==ends.keys();ids.add(ident);starts[ident]=e
                prior=attempts.setdefault(name,[]);assert len(prior)<3
                if prior:
                    terminal=ends[prior[-1]['request_id']]
                    assert terminal['event']=='failed'
                    if terminal['http_status']==503:
                        assert name==TARGET and len(prior)==1 and terminal['exception']=='InternalServerError'
                        assert e['body_sha256']==read(OLDN/'PROPOSED_503_RECOVERY.json')['original_body_sha256']
                    else:
                        assert terminal['http_status'] is None and terminal['exception'] in ('APIConnectionError','APITimeoutError')
                    assert e['body_sha256']==prior[-1]['body_sha256']
                    assert (datetime.fromisoformat(e['timestamp_utc'])-datetime.fromisoformat(terminal['timestamp_utc'])).total_seconds()>=[5,15][len(prior)-1]
                prior.append(e)
                req=read(e['request_file']);bindings[e['request_file']]=sha(e['request_file'])
                assert req['endpoint']=='https://api.openai.com/v1/responses' and req['model']==MODEL
                assert req['reasoning']=={'effort':'low'} and req['max_output_tokens']==16384 and req['sdk_retries']==0
                assert all(sha(i['path'])==i['sha256'] for i in req['images'])
                assert req['body_sha256']==e['body_sha256']
            else:
                assert ident in starts and ident not in ends;ends[ident]=e
                if e['event']=='completed':
                    path=e['response_file'];raw=read(path);assert raw['usage']==e['usage']
                    assert raw['model']==e['response_model']==MODEL;models[raw['model']]+=1;statuses[raw['status']]+=1
                    assert not [c for item in raw['output'] for c in item.get('content',[]) if c.get('type')=='refusal']
                    if raw['status']!='completed':
                        assert raw['status']=='incomplete' and raw['incomplete_details']['reason']=='max_output_tokens'
                        assert len(attempts[name])==1
                else:
                    path=e['request_file'].replace('.request.json','.error.json');raw=read(path)
                    assert raw['usage'] is None and e['usage'] is None
                    assert (e['stage']==TARGET and e['http_status']==503 and e['exception']=='InternalServerError') or (e['http_status'] is None and e['exception'] in ('APIConnectionError','APITimeoutError'))
                bindings[path]=sha(path)
                if e['usage']:
                    for k in ('input_tokens','output_tokens','total_tokens'):usage[k]+=e['usage'][k]
        assert starts.keys()==ends.keys() and len(starts)<=CAPS[arm]
        ledger[arm]=dict(started=len(starts),completed=sum(e['event']=='completed' for e in ends.values()),
            failed=sum(e['event']=='failed' for e in ends.values()),open=0,usage=dict(usage),
            unknown_usage_requests=sum(e.get('usage') is None for e in ends.values()),response_models=dict(models),response_statuses=dict(statuses),amount=None)
    assert len(ids)<=135
    target_events=[json.loads(l) for l in (N/'full/requests.jsonl').read_text().splitlines() if json.loads(l)['stage']==TARGET]
    assert sum(e['event']=='started' for e in target_events)==2
    assert sum(e['event']=='failed' and e.get('http_status')==503 for e in target_events)==1
    assert sum(e['event']=='completed' for e in target_events)==1
    metrics=read(N/'metrics/RESULTS.json');rows=metrics['rows'];pages=protocol['pages'];index={(r['page'],r['arm']):r for r in rows}
    assert len(rows)==len(index)==100 and set(index)==set(product(pages,ARMS))
    names=read(ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json')['metrics']
    mp=read(N/'metrics/PROTOCOL.json')
    for field in ('inputs','weights'):assert all(sha(p)==h for p,h in mp[field].items())
    for row in rows:
        assert row['model']==MODEL and row['status'] in ('success','failed','not_run')
        if row['status']=='success':
            folder=Path(row['render_folder']);cap=read(folder/'render/GeneratedScreen.json')
            assert cap['typechecked'] and not cap['pageErrors'];assert sha(folder/'render/GeneratedScreen.png')==row['image_sha256']
            assert set(row['metrics'])==set(names) and all(v is None or finite(v) for v in row['metrics'].values())
            if row['arm']!='direct_rn':
                unified=compose(read(folder/'shallow.json'),read(folder/'local.json'),read(N/'SOURCES.json')[row['page']]['preflight'])
                assert compile_rn(unified)[0]==(folder/'GeneratedScreen.tsx').read_text()
            bindings[str(folder/'GeneratedScreen.tsx')]=sha(folder/'GeneratedScreen.tsx')
        else:assert row['metrics'] is None and row['render_folder'] is None
        if row['arm'] in CAPS:
            origin=N/row['arm']/('page-'+row['page'])
            if row['status']=='not_run':assert row['first_generation_evaluable'] is None
            else:
                if row['arm']=='full':
                    stages=list(origin.glob('*-*/ACCEPTED.json'));groups=read(N/'SOURCES.json')[row['page']]['preflight']['groups']
                    first=row['status']=='success' and len(stages)==math.ceil(len(groups)/12)+math.ceil(len(groups)/3) and all(read(s)['attempt']==1 for s in stages)
                else:first=row['status']=='success' and read(origin/'v1.VALIDATION.json')['valid']
                assert first==row['first_generation_evaluable']
    arms={};pairs=[]
    for arm in ARMS:
        subset=[index[p,arm] for p in pages];good=[r for r in subset if r['status']=='success']
        means={}
        for k in names:
            finite_rows=[r for r in good if finite(r['metrics'][k])]
            means[k]=dict(n=len(finite_rows),pages=[r['page'] for r in finite_rows],mean=fmean(r['metrics'][k] for r in finite_rows) if finite_rows else None)
        arms[arm]=dict(planned=20,success=len(good),failed=sum(r['status']=='failed' for r in subset),
            not_run=sum(r['status']=='not_run' for r in subset),first_success=sum(r['first_generation_evaluable'] is True for r in subset) if arm in CAPS else None,means=means)
        if arm=='full':continue
        common=[p for p in pages if all(index[p,a]['status']=='success' for a in ('full',arm))];paired={}
        for k in names:
            selected=[p for p in common if all(finite(index[p,a]['metrics'][k]) for a in ('full',arm))]
            a=[index[p,'full']['metrics'][k] for p in selected];b=[index[p,arm]['metrics'][k] for p in selected]
            ma,mb,delta=[fmean(v) if v else None for v in (a,b,[x-y for x,y in zip(a,b)])]
            if selected:assert math.isclose(ma-mb,delta,rel_tol=1e-10,abs_tol=1e-12)
            paired[k]=dict(n=len(selected),pages=selected,full_mean=ma,other_mean=mb,full_minus_other=delta,direction='lower' if k in LOWER else 'higher')
        pairs.append(dict(other_arm=arm,common_n=len(common),common_pages=common,metrics=paired))
    for p in [Path(__file__),N/'PROTOCOL.json',N/'MATRIX.json',N/'metrics/RESULTS.json',N/'PROGRESS.json']:bindings[str(p)]=sha(p)
    put('AUDIT_REPORT.json',dict(created=now(),model=MODEL,arms=arms,pairs=pairs,ledger=ledger,bindings=bindings,
        all100_cells=True,all14_metrics=True,failures_null=True,original_results_unchanged=True,no_model_pooling=True,no_composite_score=True))
    put('ALL_100_CELLS.json',rows)
    lines=['Terra固定20页：同模型对照与消融58','',
        'gpt-5.6-terra(low)，全新生成；修复后的producer14、严格原schema、固定feedback_v6。原历史结果不变。',
        '首次：所有初始逻辑响应均接受且输出可评测；最终：允许每阶段一次结构纠错。消融复用同份DSL，不是重新生成。','',
        '|实验臂|首次可评测/20|最终可评测/20|失败|未跑|','|---|---|---|---|---|']
    for a,r in arms.items():lines.append(f"|{a}|{r['first_success'] if r['first_success'] is not None else '不适用'}|{r['success']}|{r['failed']}|{r['not_run']}|")
    lines+=['','以下四项来自双方均可评测的配对页；文字位置指标不等于所有组件正确。',
        '|比较对象|共同n|SSIM full/other ↑|LPIPS full/other ↓|Text IoU full/other ↑|Center error full/other ↓|','|---|---|---|---|---|---|']
    for pair in pairs:
        vals=[]
        for k in KEYS:
            v=pair['metrics'][k];vals.append(f"{v['full_mean']:.6f}/{v['other_mean']:.6f} (n={v['n']})" if v['n'] else 'null(n=0)')
        lines.append('|'+pair['other_arm']+'|'+str(pair['common_n'])+'|'+'|'.join(vals)+'|')
    lines+=['','14指标、逐指标配对名单/n及负向结果见AUDIT_REPORT.json；全100行见ALL_100_CELLS.json。',
        '物理账本：'+json.dumps(ledger,ensure_ascii=False),
        '局部边界/源位置门槛只作诊断；未筛除低分截图，未放宽约束、删内容、按分数选择输出。',
        '固定20页参与过开发、每条件单次生成；直接RN与分阶段DSL请求/纠错预算不同。不能称独立留出验证、等预算比较、孤立DSL因果或跨模型排名。',
        '借用GUIGroup上游，不是本文贡献。Terra本轮使用producer14；旧GLM/DeepSeek20页使用producer9，不能无说明合并成同版本三模型实验。']
    with (N/'REPORT.md').open('x') as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps(arms,ensure_ascii=False))


if __name__=='__main__':run()
