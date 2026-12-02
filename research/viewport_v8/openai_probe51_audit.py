"""Read-only audit of the bounded new-generation probe, all cells retained."""
from collections import Counter
from datetime import datetime
from pathlib import Path
import json
import math
from viewport_v4.common import ROOT, read, sha, now
from viewport_v3.contracts import check_shallow
from viewport_v4.contracts import check_local
from viewport_v4.compiler import compose
from viewport_v6.compiler import compile_rn
from viewport_v4.live import ocr_evidence
from .layout_capacity_v2 import diagnose
from .producer_v14 import PREFIX
from .source_advance_evidence_v3 import validated_chunk,compact

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
N=OUT/'openai-source-brackets-probe51'


def save(path,value):
    with path.open('x') as f:json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)


def run():
    protocol=read(N/'PROTOCOL.json');progress=read(N/'PROGRESS.json')
    assert progress['status']=='generation_complete_metrics_pending' and progress['pid'] is None
    assert sha(N/'PROTOCOL.json')==read(N/'PROTOCOL_BINDING.json')['sha256']
    assert sha(N/'FREEZE.json')==protocol['freeze_sha256']
    counts={}
    for path in [N/'FREEZE.json',OUT/'fixed20-within-model-study-18-inputbinding1/FREEZE.json',
                 ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json',
                 OUT/'openai-unified-probe37/FREEZE.json',OUT/'openai-source-advance-probe44/FREEZE.json',
                 Path(protocol['source_reference_cache'])/'FREEZE.json']:
        bindings=read(path)
        bindings=bindings.get("bindings",bindings)
        assert all(sha(p)==h for p,h in bindings.items()),str(path)
        counts[str(path)]=len(bindings)
    sources=read(N/'SOURCES.json')
    source_prompt_checks=0
    events=[json.loads(line) for line in (N/'requests.jsonl').read_text().splitlines()]
    starts={};ends={};stage_attempts={};statuses=Counter();known_tokens=Counter()
    for event in events:
        ident=event['request_id'];name=event['stage'];statuses[event['event']]+=1
        assert event['model']==protocol['model']
        if event['event']=='started':
            assert ident not in starts and not (starts.keys()-ends.keys())
            starts[ident]=event;prior=stage_attempts.setdefault(name,[])
            assert len(prior)<3
            if prior:
                old=ends[prior[-1]['request_id']]
                assert old['event']=='failed' and old['http_status'] is None
                assert old['exception'] in ('APIConnectionError','APITimeoutError')
                assert event['body_sha256']==prior[-1]['body_sha256']
                elapsed=(datetime.fromisoformat(event['timestamp_utc'])-datetime.fromisoformat(old['timestamp_utc'])).total_seconds()
                assert elapsed>=([5,15][len(prior)-1]-.1)
            prior.append(event)
            req=read(event['request_file'])
            assert req['endpoint']=='https://api.openai.com/v1/responses'
            assert req['model']==protocol['model'] and req['max_output_tokens']==16384
            assert req['sdk_retries']==0 and req['reasoning']=={'effort':'low'}
            assert req['text']['format']=={'type':'json_object'} and req['store'] is False
            tables=[t for t in req['prompt'] if PREFIX in t]
            if '-local' in name and name.endswith('-v1'):
                assert len(tables)==1
                page=name.split('-')[0][1:]
                plan=json.loads(next(t for t in req['prompt'] if 'SOURCE_AND_PLAN=' in t).split('SOURCE_AND_PLAN=',1)[1])
                table=json.loads(tables[0].split(PREFIX,1)[1])
                ids={g['id'] for g in plan['groups']}
                chunk=[g for g in sources[page]['preflight']['groups'] if g['id'] in ids]
                cache=read(Path(protocol['source_reference_cache'])/(page+'.json'))
                assert table==compact(validated_chunk(sources[page],chunk,cache),plan)
                source_prompt_checks+=1
            else:assert not tables
        else:
            assert ident in starts and ident not in ends;ends[ident]=event
            if event['event']=='completed':
                response=read(event['response_file'])
                assert event['response_model']==response['model']==protocol['model']
                assert event['usage']==response['usage']
                if response['status']!='completed':
                    assert response['status']=='incomplete' and response['incomplete_details']['reason']=='max_output_tokens'
                for key in ['input_tokens','output_tokens','total_tokens']:known_tokens[key]+=response['usage'][key]
            else:
                assert event['usage'] is None and event['amount_usd'] is None
    assert starts.keys()==ends.keys() and len(starts)<=protocol['physical_cap']==20
    sources=read(N/'SOURCES.json');measured=read(N/'metrics/RESULTS.json')
    assert len(measured['rows'])==2
    metrics={r['page']:r for r in measured['rows']};assert set(metrics)==set(protocol['pages'])
    metric_protocol=read(N/'metrics/PROTOCOL.json')
    assert all(sha(p)==h for p,h in metric_protocol['inputs'].items())
    assert all(sha(p)==h for p,h in metric_protocol['weights'].items())
    expected_metrics=read(ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json')['metrics']
    rows=[]
    for page in protocol['pages']:
        folder=N/('page-'+page);result=read(folder/'RESULT.json')
        assert progress['pages'][page]==result
        stages=[]
        for accepted in sorted(folder.glob('*/ACCEPTED.json')):
            a=read(accepted);assert a['attempt'] in (1,2)
            stages.append({'name':accepted.parent.name,'attempt':a['attempt']})
            for attempt in range(1,a['attempt']+1):
                diag=read(accepted.parent/f'v{attempt}.DIAGNOSTICS.json')
                assert diag['pipeline_valid']==(attempt==a['attempt'])
            assert not (accepted.parent/'v3.txt').exists()
        row={'page':page,'status':result['status'],'stages':stages,'metrics':metrics[page]['metrics'],
             'first_generation_evaluable':False,'geometry_pass':None,'anchor_gate_pass':None}
        if result['status']=='evaluable':
            groups=sources[page]['preflight']['groups'];sh=read(folder/'shallow.json');local=read(folder/'local.json')
            assert check_shallow(sh,groups)['valid'] and check_local(local,sh,groups)['valid']
            unified=compose(sh,local,sources[page]['preflight']);assert unified==read(folder/'unified-dsl.json')
            code,proof=compile_rn(unified)
            assert code==(folder/'GeneratedScreen.tsx').read_text() and proof==read(folder/'COMPILE_PROOF.json')
            assert len(stages)==math.ceil(len(groups)/12)+math.ceil(len(groups)/3)
            first=all(s['attempt']==1 for s in stages);assert first==result['first_generation_evaluable']
            capture=read(folder/'render/GeneratedScreen.json');assert capture['typechecked'] and not capture['pageErrors']
            scores=row['metrics'];assert set(scores)==set(expected_metrics) and len(scores)==14
            assert all(isinstance(v,(int,float)) and math.isfinite(v) for v in scores.values())
            assert sha(folder/'render/GeneratedScreen.png')==metrics[page]['image_sha256']
            geo=read(folder/'evaluation/GEOMETRY.json');anchor=read(folder/'evaluation/ANCHORS.json')
            assert geo['geometry_pass']==(len(geo['issues'])==0)
            for label in anchor['label_anchors']:
                if label['status']=='matched':
                    a,b=label['actual_box'],label['source_box']
                    center=math.hypot((a[0]+a[2]-b[0]-b[2])/2,(a[1]+a[3]-b[1]-b[3])/2)
                    edge=max(abs(x-y) for x,y in zip(a,b))
                    assert abs(center-label['center_distance_px'])<1e-8
                    assert label['position_pass']==(center<=8 and edge<=12)
            assert anchor['label_passes']==sum(r['position_pass'] for r in anchor['label_anchors'])
            assert anchor['control_passes']==sum(r['passed'] for r in anchor['control_checks'])
            assert anchor['anchor_gate_pass']==(anchor['label_passes']>=math.ceil(.8*anchor['label_denominator']) and all(r['passed'] for r in anchor['control_checks']))
            capacity=diagnose(local,capture,read(folder/'STRONG_GATE.json'),ocr_evidence(sources[page]))
            row.update(first_generation_evaluable=first,geometry_pass=geo['geometry_pass'],
                       geometry_issues=dict(Counter(i['code'] for i in geo['issues'])),
                       anchor_gate_pass=anchor['anchor_gate_pass'],label_passes=anchor['label_passes'],label_n=anchor['label_denominator'],
                       control_passes=anchor['control_passes'],control_n=anchor['control_denominator'],capacity=capacity)
        else:assert row['metrics'] is None
        rows.append(row)
    summary={'model':protocol['model'],'pages':2,'first_evaluable':sum(r['first_generation_evaluable'] for r in rows),
             'final_evaluable':sum(r['status']=='evaluable' for r in rows),'geometry_pass':sum(r['geometry_pass'] is True for r in rows),
             'anchor_gate_pass':sum(r['anchor_gate_pass'] is True for r in rows)}
    bindings={str(p):sha(p) for p in [Path(__file__),N/'PROTOCOL.json',N/'PROGRESS.json',N/'requests.jsonl',N/'metrics/RESULTS.json']}
    save(N/'AUDIT_REPORT.json',{'created':now(),'summary':summary,'rows':rows,'ledger':dict(statuses),'known_usage':dict(known_tokens),
          'unknown_usage_requests':statuses['failed'],'money_not_imputed':True,'hash_counts':counts,'bindings':bindings,
          'no_composite_score':True,'no_model_pooling':True,'visual_review_pending':True,'source_prompt_checks':source_prompt_checks,
          'promotion_gate_pass':summary['first_evaluable']==2 and summary['final_evaluable']==2 and summary['geometry_pass']==2 and summary['anchor_gate_pass']==2,
          'limits':'Targeted development pages, new generation; no matched prompt ablation, no broad stability or GLM/DeepSeek improvement claim.'})
    print(summary,dict(statuses))


if __name__=='__main__':run()
