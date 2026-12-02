"""Audit bounded fresh generations, independently of historical model outputs."""
import json
import math
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import fmean
from viewport_v4.common import read, sha, now, ROOT
from viewport_v3.contracts import check_shallow
from viewport_v4.contracts import check_local
from viewport_v4.compiler import compose
from viewport_v6.compiler import compile_rn
from .unified_probe56_v2 import N, OLD, MODELS, PAGES, CACHE, verify
from .source_advance_evidence_v3 import validated_chunk, compact
from .producer_v14 import PREFIX


def put(name, value):
    with (N/name).open('x') as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)


def run():
    verify()
    state = read(N/'PROGRESS.json')
    assert state['status'] == 'generation_complete_metrics_pending' and state['pid'] is None
    protocol = read(N/'PROTOCOL.json')
    sources = read(N/'SOURCES.json')
    ledger = {}; request_ids = set(); request_bindings = {}; prompt_checks = 0
    for model in MODELS:
        events = [json.loads(line) for line in (N/model/'requests.jsonl').read_text().splitlines()]
        starts = {}; ends = {}; attempts = {}; known = Counter(); response_models = Counter()
        for event in events:
            ident = event['request_id']; stage = event['stage']
            assert event['model'] == model
            if event['event'] == 'started':
                assert ident not in request_ids and starts.keys() == ends.keys()
                request_ids.add(ident); starts[ident] = event
                prior = attempts.setdefault(stage, [])
                assert len(prior) < 3
                if prior:
                    last = ends[prior[-1]['request_id']]
                    assert last['event'] == 'failed' and last['http_status'] is None
                    assert last['exception'] in ('APIConnectionError', 'APITimeoutError')
                    assert event['body_sha256'] == prior[-1]['body_sha256']
                    assert (datetime.fromisoformat(event['timestamp_utc'])-datetime.fromisoformat(last['timestamp_utc'])).total_seconds() >= [5,15][len(prior)-1]
                prior.append(event)
                req = read(event['request_file']); request_bindings[event['request_file']] = sha(event['request_file'])
                assert req['model'] == model and req['endpoint'] == protocol['endpoint']
                assert req['max_output_tokens'] == 16384 and req['sdk_retries'] == 0
                assert all(sha(im['path']) == im['sha256'] for im in req['images'])
                assert req['body_sha256'] == event['body_sha256']
                tables = [t for t in req['prompt'] if PREFIX in t]
                if '-local' in stage:
                    assert sum(t.startswith('WIRE_CONTRACT_GUIDE=') for t in req['prompt']) == 1
                if '-local' in stage and stage.endswith('-v1'):
                    assert len(tables) == 1
                    page = stage.split('-')[0][1:]
                    plan = json.loads(next(t for t in req['prompt'] if 'SOURCE_AND_PLAN=' in t).split('SOURCE_AND_PLAN=',1)[1])
                    ids = {g['id'] for g in plan['groups']}
                    groups = [g for g in sources[page]['preflight']['groups'] if g['id'] in ids]
                    assert json.loads(tables[0].split(PREFIX,1)[1]) == compact(validated_chunk(sources[page],groups,read(CACHE/(page+'.json'))),plan)
                    prompt_checks += 1
                else:
                    assert not tables
            else:
                assert ident in starts and ident not in ends
                ends[ident] = event
                path = event['response_file'] if event['event']=='completed' else event['error_file']
                raw = read(path); request_bindings[path] = sha(path)
                assert raw['usage'] == event['usage']
                actual = event.get('response_model')
                response_models[str(actual)] += 1
                if event['event']=='completed':
                    assert raw['model'] == actual and actual in protocol['response_aliases'][model]
                elif event['provider_outcome']=='observed_length_terminal':
                    assert raw['transport']['finish_reason'] == 'length' and raw['usage']['output_tokens'] == 16384
                else:
                    assert event['exception'] in ('APIConnectionError','APITimeoutError') and event['http_status'] is None
                    assert event['usage'] is None
                if event['usage'] is not None:
                    for key in ('input_tokens','output_tokens','total_tokens'): known[key] += event['usage'][key]
        assert starts.keys() == ends.keys() and len(starts) <= 20
        ledger[model] = {'started':len(starts), 'completed':sum(e['event']=='completed' for e in ends.values()),
                         'failed':sum(e['event']=='failed' for e in ends.values()), 'open':0,
                         'known_usage':dict(known), 'unknown_usage_requests':sum(e['usage'] is None for e in ends.values()),
                         'response_model_counts':dict(response_models), 'amount':None}
    assert len(request_ids) <= 40
    metrics = read(N/'metrics/RESULTS.json'); assert len(metrics['rows']) == 4
    mp = read(N/'metrics/PROTOCOL.json')
    for key in ('inputs','weights'): assert all(sha(p)==h for p,h in mp[key].items())
    names = read(ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json')['metrics']
    measured = {(r['model'],r['page']):r for r in metrics['rows']}
    old = read(OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json')
    old_rows = {(r['model'],r['page'],r['arm']):r for r in old['rows']}
    rows = []; summary = {}
    for result in state['rows']:
        model,page = result['model'],result['page']; folder = N/model/('page-'+page)
        assert result == read(folder/'RESULT.json')
        stages = []
        for p in sorted(folder.glob('*-*/ACCEPTED.json')):
            accepted = read(p); assert accepted['attempt'] in (1,2)
            stages.append({'stage':p.parent.name,'attempt':accepted['attempt']})
            for attempt in range(1,accepted['attempt']+1):
                diagnostic = read(p.parent/f'v{attempt}.DIAGNOSTICS.json')
                assert diagnostic['pipeline_valid'] == (attempt == accepted['attempt'])
            assert not (p.parent/'v3.txt').exists()
        row = dict(result, metrics=measured[model,page]['metrics'], stages=stages)
        if result['status']=='evaluable':
            entry = sources[page]; groups = entry['preflight']['groups']
            shallow,local = read(folder/'shallow.json'),read(folder/'local.json')
            assert check_shallow(shallow,groups)['valid'] and check_local(local,shallow,groups)['valid']
            unified = compose(shallow,local,entry['preflight'])
            assert unified == read(folder/'unified-dsl.json')
            code,proof = compile_rn(unified)
            assert code == (folder/'GeneratedScreen.tsx').read_text() and proof == read(folder/'COMPILE_PROOF.json')
            assert len(stages) == math.ceil(len(groups)/12)+math.ceil(len(groups)/3)
            assert result['first_generation_evaluable'] == all(s['attempt']==1 for s in stages)
            capture = read(folder/'render/GeneratedScreen.json')
            assert capture['typechecked'] and not capture['pageErrors']
            assert sha(folder/'render/GeneratedScreen.png') == measured[model,page]['image_sha256']
            assert set(row['metrics']) == set(names) and len(names)==14
            assert all(v is None or type(v) in (float,int) and math.isfinite(v) for v in row['metrics'].values())
            geo = read(folder/'evaluation/GEOMETRY.json'); anchors = read(folder/'evaluation/ANCHORS.json')
            row.update(geometry_pass=geo['geometry_pass'],geometry_issues=len(geo['issues']),anchor_pass=anchors['anchor_gate_pass'])
        else:
            assert row['metrics'] is None
        row['historical_first_generation_evaluable'] = old_rows[model,page,'full']['first_generation_evaluable']
        row['historical_raw_metrics'] = old_rows[model,page,'raw']['metrics']
        rows.append(row)
    for model in MODELS:
        subset = [r for r in rows if r['model']==model]
        summary[model] = {'planned':2,'first_evaluable':sum(r['first_generation_evaluable'] for r in subset),
                          'final_evaluable':sum(r['status']=='evaluable' for r in subset),
                          'failed':sum(r['status']!='evaluable' for r in subset),'not_run':0,
                          'historical_first_evaluable':sum(r['historical_first_generation_evaluable'] is True for r in subset),
                          'historical_final_evaluable':sum(r['historical_raw_metrics'] is not None for r in subset),
                          'geometry_pass':sum(r.get('geometry_pass') is True for r in subset),
                          'own_means':{k:{'n':len(v:=[r['metrics'][k] for r in subset if r['metrics'] is not None and r['metrics'][k] is not None]),'mean':fmean(v) if v else None} for k in names}}
    put('AUDIT_REPORT.json',{'created':now(),'summary':summary,'rows':rows,'ledger':ledger,'source_prompt_checks':prompt_checks,
                             'bindings':{**request_bindings,**{str(p):sha(p) for p in [Path(__file__),N/'PROTOCOL.json',N/'PROGRESS.json',N/'metrics/RESULTS.json']}},
                             'old20_results_unchanged':True,'new_first_rates_scope':'two targeted development pages per model, not20 or generalization',
                             'no_causal_prompt_claim':True,'no_composite_or_model_pooling':True})
    print(summary,ledger)


if __name__=='__main__':
    run()
