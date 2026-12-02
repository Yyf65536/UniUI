"""Read-only independent audit of the frozen study; safe during generation.

Snapshots state ledger capture times explicitly. In-flight requests stay open,
never trigger a restart, and unknown provider usage is never imputed.
"""
import json
import math
from collections import Counter,defaultdict
from pathlib import Path
from viewport_v4.common import read,save,sha,now
from .study20_v2 import N


def collect():
    protocol=read(N/'PROTOCOL.json');state=read(N/'PROGRESS.json');matrix=read(N/'MATRIX.json')
    assert sha(N/'PROTOCOL.json')==state['protocol_sha256']
    assert sha(N/'FREEZE.json')==protocol['freeze_sha256']
    assert all(sha(p)==h for p,h in read(N/'FREEZE.json').items())
    expected={(m,p,a) for m in protocol['models'] for p in protocol['pages'] for a in protocol['arms']}
    keys=[(r['model'],r['page'],r['arm']) for r in matrix]
    assert len(keys)==len(set(keys))==200 and set(keys)==expected
    starts={};ends={};per_arm={};files={};requests=[]
    for model in protocol['models']:
        for arm in ('full','direct_rn'):
            path=N/model/arm/'requests.jsonl'
            if not path.exists():
                per_arm[model+'/'+arm]={'started':0,'completed':0,'failed':0,'open':0};continue
            raw=path.read_bytes();files[str(path)]={'captured_at':now(),'sha256':__import__('hashlib').sha256(raw).hexdigest()}
            # If a writer is between write and fsync, fail this observation only.
            # No action on the running process follows an incomplete observation.
            assert raw.endswith(b'\n'),'INCOMPLETE_LEDGER_OBSERVATION_RETRY_LATER'
            events=[json.loads(line) for line in raw.splitlines()];s={};e={}
            for event in events:
                ident=event['request_id'];target=s if event['event']=='started' else e
                assert ident not in target,'duplicate request event'
                target[ident]=event
            assert e.keys()<=s.keys()
            assert len(s)<=protocol['physical_caps_per_model'][arm]
            stage_groups=defaultdict(list)
            for ident,event in s.items():
                assert ident not in starts;starts[ident]=event;stage_groups[event['stage']].append(event)
                req=read(event['request_file'])
                assert req['model']==model and req['endpoint']=='https://gateway.example.invalid/v1/chat/completions'
                assert req['max_output_tokens']==16384 and req['sdk_retries']==0
                assert req['body_sha256']==event['body_sha256']
                assert all(sha(im['path'])==im['sha256'] for im in req['images'])
                end=e.get(ident)
                record={'model':model,'arm':arm,'stage':event['stage'],'request_id':ident,'state':'open','usage':None}
                if end:
                    assert end['model']==model and end['stage']==event['stage'] and end['body_sha256']==event['body_sha256']
                    assert ident not in ends;ends[ident]=end
                    record.update(state=end['event'],usage=end.get('usage'),response_model=end.get('response_model'))
                    if end['event']=='completed':
                        response=read(end['response_file'])
                        assert response['model']==end['response_model']
                        assert response['model'] in protocol['reported_model_aliases'][model]
                        assert response['usage']==end['usage']
                    else:
                        error=read(end['error_file'])
                        assert error['exception']==end['exception']
                        record.update(exception=end['exception'],provider_outcome=end['provider_outcome'])
                requests.append(record)
            for stage,attempts in stage_groups.items():
                assert len(attempts)<=3 and len({a['body_sha256'] for a in attempts})==1
                assert sum(e.get(a['request_id'],{}).get('event')=='completed' for a in attempts)<=1
                for prior in attempts[:-1]:
                    failure=e[prior['request_id']]
                    assert failure['event']=='failed' and failure['exception'] in ('APIConnectionError','APITimeoutError') and failure['http_status'] is None
            per_arm[model+'/'+arm]={'started':len(s),'completed':sum(x['event']=='completed' for x in e.values()),
                'failed':sum(x['event']=='failed' for x in e.values()),'open':len(s)-len(e)}
    assert len(starts)<=protocol['combined_physical_cap']
    stages=[];issues=[];sources=read(N/'SOURCES.json')
    for model in protocol['models']:
        for page in protocol['pages']:
            n=len(sources[page]['preflight']['groups'])
            for kind,count in [('shallow',math.ceil(n/12)),('local',math.ceil(n/3))]:
                for i in range(1,count+1):
                    folder=N/model/'full'/('page-'+page)/f'{kind}-{i:02d}'
                    accepted=read(folder/'ACCEPTED.json') if (folder/'ACCEPTED.json').exists() else None
                    diagnostics=sorted(folder.glob('v*.DIAGNOSTICS.json')) if folder.exists() else []
                    initial=read(folder/'v1.DIAGNOSTICS.json') if (folder/'v1.DIAGNOSTICS.json').exists() else None
                    stages.append({'model':model,'page':page,'kind':kind,'index':i,
                        'first_response_schema_pass':initial['raw_wire_valid'] if initial else None,
                        'first_response_pipeline_pass':initial['pipeline_valid'] if initial else None,
                        'accepted_attempt':accepted['attempt'] if accepted else None,'responses_validated':len(diagnostics)})
                    for path in diagnostics:
                        for problem in read(path)['issues']:
                            issues.append({'model':model,'page':page,'kind':kind,'batch':i,'response':path.stem,
                                'code':problem['code'],'path':problem.get('path'),'stage':problem.get('stage')})
    return {'created':now(),'status_observed':state,'matrix_cells':len(matrix),
        'matrix_availability_counts':dict(Counter(r['availability'] for r in matrix)),
        'source_and_implementation_bindings_verified':True,
        'unique_physical_started':len(starts),'completed':sum(e['event']=='completed' for e in ends.values()),
        'failed':sum(e['event']=='failed' for e in ends.values()),'open':len(starts)-len(ends),
        'per_model_arm_ledger':per_arm,'ledger_snapshots':files,'requests':requests,
        'planned_full_stages':stages,'validation_issues':issues,'cost_unknown_not_imputed':True,
        'no_status_inferred_from_lock_or_timeout':True,'model_rankings_or_composites':False,
        'limits':'live snapshot; matrix and ledger can advance while read; not final success arithmetic'}


if __name__=='__main__':
    result=collect();dest=N/'audit-snapshots';dest.mkdir(exist_ok=True)
    name=result['created'].replace(':','-')+'.json';assert not (dest/name).exists();save(dest/name,result)
    print({k:result[k] for k in ('unique_physical_started','completed','failed','open','matrix_availability_counts')})
