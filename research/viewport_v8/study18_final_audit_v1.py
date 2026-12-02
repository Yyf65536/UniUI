"""Close the fixed20 within-model study only when all evidence is terminal.

This closes one frozen experiment, not the broader stability repair objective.
Original MATRIX/protocol/errors and historical reports remain read-only.
"""
import itertools
import json
import math
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from .study18_audit import collect as ledger_audit

N = ROOT/'outputs/viewport-v8-repair-ablation-20261105/fixed20-within-model-study-18-inputbinding1'


def run(snapshot_path):
    path = Path(snapshot_path); snapshot = read(path); protocol = read(N/'PROTOCOL.json')
    state = read(N/'PROGRESS.json')
    assert state['status'] == 'generation_complete_pending_direct_review_and_all_metrics' and state['pid'] is None
    assert snapshot['generation_state_observed'] == state, 'FINAL_SNAPSHOT_REQUIRED'
    assert not snapshot['metric_files_still_being_written']
    frozen = read(N/'FREEZE.json'); assert all(sha(p)==h for p,h in frozen.items())
    upstream = read(ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json')['bindings']
    assert all(sha(p)==h for p,h in upstream.items())
    ledger = ledger_audit(); assert ledger['open'] == 0
    length_terminal_evidence = []
    connection_retry_evidence = []
    for model in protocol['models']:
        for arm in ('full','direct_rn'):
            events = [json.loads(line) for line in (N/model/arm/'requests.jsonl').read_text().splitlines()]
            starts = [e for e in events if e['event']=='started']
            for event in events:
                if event['event'] != 'failed': continue
                error = read(event['error_file'])
                if event['provider_outcome'] == 'observed_length_terminal':
                    assert error['transport']['finish_reason']=='length'
                    assert error['response_model']==event['response_model'] and error['response_model'] in protocol['reported_model_aliases'][model]
                    assert error['usage']==event['usage'] and error['usage']['output_tokens']==16384
                    length_terminal_evidence.append({'model':model,'arm':arm,'stage':event['stage'],
                        'response_model':error['response_model'],'error_file':event['error_file'],
                        'sha256':sha(event['error_file']),'usage':error['usage'],
                        'finish_reason':'length','no_retry':True,'not_permission_or_policy_refusal':True})
                else:
                    assert event['exception'] in ('APIConnectionError','APITimeoutError') and event['http_status'] is None
                    assert event['usage'] is None and event['provider_outcome']=='unknown'
                    attempts = [e for e in starts if e['stage']==event['stage']]
                    index = next(i for i,e in enumerate(attempts) if e['request_id']==event['request_id'])
                    assert len(attempts)<=3 and index+1 < len(attempts)
                    delay = (datetime.fromisoformat(attempts[index+1]['timestamp_utc'])-datetime.fromisoformat(event['timestamp_utc'])).total_seconds()
                    assert delay >= protocol['backoff_seconds'][index]
                    connection_retry_evidence.append({'model':model,'arm':arm,'stage':event['stage'],
                        'physical_attempts':len(attempts),'backoff_observed_seconds':delay,
                        'failure_usage':None,'server_result':'unknown','amount_usd':None,
                        'error_file':event['error_file'],'sha256':sha(event['error_file'])})
    rows = snapshot['rows']; lookup = {(r['model'],r['page'],r['arm']):r for r in rows}
    assert len(rows) == len(lookup) == 200
    assert set(lookup) == set(itertools.product(protocol['models'],protocol['pages'],protocol['arms']))
    names = read(ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json')['metrics']
    bindings = {str(path):sha(path), str(N/'PROTOCOL.json'):sha(N/'PROTOCOL.json'), str(N/'MATRIX.json'):sha(N/'MATRIX.json')}
    failures = []; first_pages = {}; stats = {}; arithmetic = 0
    for row in rows:
        status = row['measured_availability']; assert status in ('evaluable','unavailable','not_run'), row
        if status == 'evaluable':
            assert row['metrics'] is not None and set(row['metrics']) == set(names)
            assert sha(row['metric_receipt']) == row['metric_receipt_sha256']
            bindings[row['metric_receipt']] = row['metric_receipt_sha256']
            cm = row['common_measurement']; assert cm is not None
            assert sha(cm['receipt']) == cm['receipt_sha256'];bindings[cm['receipt']] = cm['receipt_sha256']
            folder = Path(cm['folder']); capture = read(folder/'render/GeneratedScreen.json')
            assert capture['typechecked'] and not capture['pageErrors']
            quality_folder = folder if row['arm']=='direct_rn' else Path(row['render_folder'])
            assert sha(quality_folder/'render/GeneratedScreen.png') == row['image_sha256']
        else:
            assert row['metrics'] is None
        if row['arm'] not in ('full','direct_rn'):continue
        model, page, arm = row['model'], row['page'], row['arm']
        folder = N/model/arm/('page-'+page)
        if arm == 'full':
            stages = list(folder.glob('*-*/ACCEPTED.json'))
            groups = len(read(N/'SOURCES.json')[page]['preflight']['groups'])
            first = status=='evaluable' and len(stages)==math.ceil(groups/12)+math.ceil(groups/3) and all(read(p)['attempt']==1 for p in stages)
        else:
            validation = folder/'v1.VALIDATION.json'
            first = status=='evaluable' and validation.exists() and read(validation)['valid']
        assert first == (row.get('first_generation_evaluable') is True)
        if first:first_pages.setdefault(model,{}).setdefault(arm,[]).append(page)
        if status != 'evaluable':
            original = read(folder/'RESULT.json') if (folder/'RESULT.json').exists() else None
            cm = row['common_measurement']; compile_codes=[]
            if cm:
                log = Path(cm['folder'])/'render.log'
                if log.exists(): compile_codes=sorted(set(re.findall(r'\bTS\d+\b',log.read_text())))
            error = (original or {}).get('error','')
            category = ('not_run' if status=='not_run' else 'compile_or_render_failure' if cm else
                        'budget_exhaustion' if error=='PHYSICAL_CAP' else
                        'output_length_terminal' if 'length' in error.lower() else 'generation_contract_failure')
            failures.append({'model':model,'page':page,'arm':arm,'category':category,
                'original_result':original,'measurement':cm,'compiler_error_codes':compile_codes,'metrics':None})
    for model in protocol['models']:
        stats[model] = {}
        for arm in protocol['arms']:
            subset = [lookup[model,p,arm] for p in protocol['pages']]
            means = {}
            strict_means = {}
            for name in names:
                for target, valid in [(means,[r for r in subset if r['metrics'] is not None]),
                                      (strict_means,[r for r in subset if r['automated_conformance_pass'] is True])]:
                    valid = [r for r in valid if type(r['metrics'][name]) in (int,float) and math.isfinite(r['metrics'][name])]
                    values = [r['metrics'][name] for r in valid]
                    target[name] = {'n':len(values),'pages':[r['page'] for r in valid],'mean':sum(values)/len(values) if values else None}
            stats[model][arm] = {'denominator':20,
                'evaluable':sum(r['measured_availability']=='evaluable' for r in subset),
                'unavailable':sum(r['measured_availability']=='unavailable' for r in subset),
                'not_run':sum(r['measured_availability']=='not_run' for r in subset),
                'first_generation_evaluable':len(first_pages.get(model,{}).get(arm,[])) if arm in ('full','direct_rn') else None,
                'geometry_pass':sum(bool(r['common_measurement'] and r['common_measurement']['result'].get('geometry_pass')) for r in subset),
                'anchor_pass':sum(bool(r['common_measurement'] and r['common_measurement']['result'].get('anchor_gate_pass')) for r in subset),
                'automated_conformance_pass':sum(r['automated_conformance_pass'] is True for r in subset),
                'own_evaluable_means':means,'strict_subset_means':strict_means}
    for pair in snapshot['paired_available_metrics']:
        for name,v in pair['metrics'].items():
            valid = [p for p in protocol['pages'] if all(lookup[pair['model'],p,a]['metrics'] is not None and type(lookup[pair['model'],p,a]['metrics'][name]) in (int,float) and math.isfinite(lookup[pair['model'],p,a]['metrics'][name]) for a in ('full',pair['other_arm']))]
            assert valid==v['pages'] and len(valid)==v['n']
            a=[lookup[pair['model'],p,'full']['metrics'][name] for p in valid];b=[lookup[pair['model'],p,pair['other_arm']]['metrics'][name] for p in valid]
            for key,values in [('full_mean',a),('other_mean',b),('paired_full_minus_other_mean',[x-y for x,y in zip(a,b)])]:
                expected=sum(values)/len(values) if values else None
                assert v[key] is None if expected is None else math.isclose(v[key],expected,rel_tol=1e-12,abs_tol=1e-12)
            arithmetic += 1
    generation_diagnostics = {}
    for model in protocol['models']:
        stages = [s for s in ledger['planned_full_stages'] if s['model']==model]
        attempted = [s for s in stages if s['responses_validated']>0]
        initial_issues = [x for x in ledger['validation_issues'] if x['model']==model and x['response']=='v1.DIAGNOSTICS']
        requests = [r for r in ledger['requests'] if r['model']==model]
        known = [r['usage'] for r in requests if r['usage'] is not None]
        generation_diagnostics[model] = {
            'planned_full_logical_stages': len(stages),
            'full_stages_with_validated_response': len(attempted),
            'full_stages_without_validated_response': len(stages)-len(attempted),
            'initial_schema_pass': sum(s['first_response_schema_pass'] is True for s in attempted),
            'initial_pipeline_contract_pass': sum(s['first_response_pipeline_pass'] is True for s in attempted),
            'accepted_after_one_correction': sum(s['accepted_attempt']==2 for s in stages),
            'initial_issue_occurrences_by_code': dict(Counter(x['code'] for x in initial_issues)),
            'physical_requests_with_known_usage': len(known),
            'physical_requests_with_unknown_usage': len(requests)-len(known),
            'known_input_tokens': sum(u.get('input_tokens',u.get('prompt_tokens',0)) for u in known),
            'known_output_tokens': sum(u.get('output_tokens',u.get('completion_tokens',0)) for u in known),
            'known_usage_includes_length_failures': True, 'money_not_imputed': True,
            'stage_counts_are_not_page_success_rates': True}
    for p,h in ledger['ledger_snapshots'].items():bindings[p]=h['sha256']
    assert all(sha(p)==h for p,h in bindings.items())
    result={'created':now(),'status':'frozen_experiment_evidence_complete_stability_goal_not_complete',
        'models':stats,'rows':rows,'within_model_pairs':snapshot['paired_available_metrics'],
        'first_pages':first_pages,'failures':failures,'ledger':ledger,'generation_diagnostics':generation_diagnostics,
        'length_terminal_evidence':length_terminal_evidence,
        'connection_retry_evidence':connection_retry_evidence,
        'verified_cells':200,'frozen_hashes':len(frozen),'upstream_hashes':len(upstream),
        'paired_metric_arithmetic_checks':arithmetic,'bindings':bindings,
        'new_api_calls':0,'new_renders':0,'no_cross_model_ranking_or_composite':True,
        'limitations':protocol['known_limits']+[protocol['ablation_limit'],
            'All evaluable renders scored, including geometry/source-anchor failures; per-metric n retained.',
            'First logical accepted response is distinct from physical attempt count.',
            'Shared GUIGroup is borrowed upstream; no isolated causal DSL inference.',
            'Prospective offline repairs were not injected into this frozen run.']}
    target=N/'FINAL_WITHIN_MODEL_AUDIT.v1.json';assert not target.exists();save(target,result)
    lines=['Fixed20 within-model study: final frozen-run results','']
    for model,arms in stats.items():
        lines.append(model)
        for arm,x in arms.items():
            first = str(x['first_generation_evaluable'])+'/20' if arm in ('full','direct_rn') else 'inherited; no new generation'
            lines.append(f"  {arm}: first {first}; evaluable {x['evaluable']}/20; unavailable {x['unavailable']}; not_run {x['not_run']}; geometry {x['geometry_pass']}/20; source anchors {x['anchor_pass']}/20; combined {x['automated_conformance_pass']}/20")
            for name,v in x['own_evaluable_means'].items():lines.append(f"    {name}: mean={v['mean']}, n={v['n']}")
        lines.append('')
    lines.append('Within-model paired continuous metrics (same pages, per metric):')
    for pair in result['within_model_pairs']:
        lines.append(pair['model']+' full vs '+pair['other_arm'])
        for name,v in pair['metrics'].items():lines.append(f"  {name}: full={v['full_mean']}, other={v['other_mean']}, difference={v['paired_full_minus_other_mean']}, n={v['n']}, pages={','.join(v['pages'])}")
    lines+=['','Unavailable/not-run generation cells:']
    for f in failures:lines.append(f"{f['model']} {f['page']} {f['arm']}: {f['category']} {f['compiler_error_codes']}; scores=null")
    lines+=['','Ledger: '+str(ledger['per_model_arm_ledger']),f"Physical total={ledger['unique_physical_started']}, completed={ledger['completed']}, failed={ledger['failed']}, open={ledger['open']}"]
    lines+=['','Per-model initial DSL stage diagnostics (not page success rates):']
    lines += [model+': '+str(value) for model,value in generation_diagnostics.items()]
    lines+=['']+result['limitations']
    with (N/'FINAL_WITHIN_MODEL_REPORT.v1.txt').open('x') as stream:stream.write('\n'.join(lines)+'\n')
    print({'models':{m:{a:{k:v for k,v in s.items() if 'means' not in k} for a,s in arms.items()} for m,arms in stats.items()},'physical':ledger['unique_physical_started'],'failed':ledger['failed'],'open':ledger['open']})


if __name__ == '__main__':
    import sys
    run(sys.argv[1])
