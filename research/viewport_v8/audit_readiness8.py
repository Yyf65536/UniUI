"""Read-only request and first-generation audit; writes new audit artifacts."""
import json
from pathlib import Path
from collections import Counter
from viewport_v4.common import ROOT,read,save,sha,now
from .replay import OUT


def audit(model):
    n=OUT/('full-page-development-8-'+model);protocol=read(n/'PROTOCOL.json')
    assert read(n/'PROGRESS.json')['status']=='completed_pending_review'
    assert all(sha(p)==h for p,h in read(n/'FREEZE.json').items())
    events=[json.loads(x) for x in (n/'requests.jsonl').read_text().splitlines()]
    starts={};ends={};response_models=Counter()
    for event in events:
        rid=event['request_id']
        if event['event']=='started':
            assert rid not in starts;starts[rid]=event;q=read(event['request_file'])
            assert q['sdk_retries']==0 and q['max_output_tokens']==16384 and q['model']==model
            assert q['endpoint']=='https://gateway.example.invalid/v1/chat/completions'
            assert q['body_sha256']==event['body_sha256']
            for im in q['images']:assert sha(im['path'])==im['sha256']
        else:
            assert rid in starts and rid not in ends;ends[rid]=event
            if event['event']=='completed':
                raw=read(event['response_file']);assert raw['model']==event['response_model']
                assert event['response_model'] in ([model] if model.startswith('glm') else [model,'deepseek/deepseek-flash','deepseek-flash'])
                response_models[event['response_model']]+=1
    assert starts.keys()==ends.keys() and len(starts)<=protocol['physical_cap']
    initial=[];accepted=[]
    for stage in ['shallow-01','local-01','local-02','local-03']:
        p=n/'page-177'/stage;d=read(p/'v1.DIAGNOSTICS.json');a=read(p/'ACCEPTED.json')
        initial.append({'stage':stage,'raw_wire_valid':d['raw_wire_valid'],'pipeline_valid':d['pipeline_valid'],
            'issues':d['issues'],'accepted_attempt':a['attempt']})
        assert a['attempt'] in (1,2);accepted.append(a)
    page=read(n/'page-177/RESULT.json');common=read(OUT/('common-evaluation-8-'+model)/'RESULT.json')
    first_raw=all(x['raw_wire_valid'] for x in initial);first_pipeline=all(x['pipeline_valid'] for x in initial)
    assert first_raw==page['first_raw_wire_schema'] and first_pipeline==page['first_pipeline_contract']
    for folder in [Path(page['first_folder']),Path(page['final_folder'])]:
        rendered=read(folder/'render/GeneratedScreen.json');assert rendered['typechecked'] and not rendered['pageErrors']
        gate=read(folder/'STRONG_GATE.json');assert gate['tolerance_pixels']==1
    report={'created':now(),'model':model,'page':'177','planned_page_denominator':1,
        'scope':'one fixed development page, not formal20 and not a model ranking',
        'physical_started':len(starts),'physical_completed':sum(e['event']=='completed' for e in ends.values()),
        'physical_failed':sum(e['event']=='failed' for e in ends.values()),'open_requests':0,
        'response_models':dict(response_models),'implementation_and_input_bindings_unchanged':True,
        'initial_stages':initial,'initial_stage_denominator':4,
        'initial_raw_valid_stages':sum(x['raw_wire_valid'] for x in initial),
        'initial_pipeline_valid_stages':sum(x['pipeline_valid'] for x in initial),
        'whole_page_first_raw_schema':first_raw,'whole_page_first_pipeline_contract':first_pipeline,
        'structural_corrections':sum(a['attempt']==2 for a in accepted),
        'first_renderable_geometry':page['first_geometry']['geometry_check_passed'],
        'first_generation_geometry':first_pipeline and page['first_geometry']['geometry_check_passed'],
        'final_geometry':page['final_geometry']['geometry_check_passed'],'common_evaluation':common,
        'final_geometry_issues':page['final_geometry']['issues'],'layout_success':False,
        'scores':None,'success_metric_mean':None,'success_metric_n':0,
        'no_14metrics_recomputed':True,'old_scores_unchanged':True}
    save(n/'AUDIT_REPORT.json',report);return report


def all_ledgers():
    starts={};ends={};duplicates=0
    paths=sorted(OUT.glob('*/requests.jsonl'))
    for path in paths:
        for line in path.read_text().splitlines():
            e=json.loads(line);target=starts if e['event']=='started' else ends;rid=e['request_id']
            if rid in target:assert target[rid]==e;duplicates+=1
            else:target[rid]=e
    assert starts.keys()==ends.keys()
    report={'created':now(),'unique_physical_requests':len(starts),'completed':sum(e['event']=='completed' for e in ends.values()),
        'failed':sum(e['event']=='failed' for e in ends.values()),'open_requests':0,
        'by_requested_model':dict(Counter(e['model'] for e in starts.values())),
        'copied_prefix_events_deduplicated':duplicates,'ledger_files':{str(p):sha(p) for p in paths},
        'formal_study_calls':0,'unknown_cost_not_imputed':True,
        'scope':'V8 only; historical original and V3-V7 calls are separately archived and not erased'}
    save(OUT/'LEDGER_AUDIT.v4.json',report);return report


if __name__=='__main__':
    for model in ('glm-5.3-flash','deepseek-v4.1-flash'):
        r=audit(model);print(model,'first stages',r['initial_pipeline_valid_stages'],'/4','final geometry',r['final_geometry'],flush=True)
    print(all_ledgers(),flush=True)
