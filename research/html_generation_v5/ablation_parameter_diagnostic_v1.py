"""Bounded identical-request diagnosis of the observed GLM HTTP400/1210."""
from pathlib import Path
from datetime import datetime,timezone
import fcntl,json,time,uuid
from viewport_v4.common import ROOT,read,save,sha
from viewport_v8.probe import system_proxy
from .ablation_factorial_v2 import build,enable_typography
from .length_client_v1 import Client,wire_body,digest
from .length_policy_v1 import LADDERS,classify
from .clients_v20 import retryable

OUT=ROOT/'outputs/html20-ablation-parameter-diagnostic-v1-20261110'
ORIGINAL=ROOT/'outputs/html20-ablation-g0c0-v2-20261110'
MODEL='glm-5.3-flash';PAGE='391';LOGICAL='p391-html1-geometry-v2'

def main():
    enable_typography();OUT.mkdir(exist_ok=True)
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (OUT/'RESULT.json').exists():return
        manifest=ORIGINAL/'PROTOCOL.json';case=read(read(manifest)['sources'])[PAGE];group=case['entry']['preflight']['groups'][0]
        folder=ORIGINAL/MODEL/'groups'/PAGE/'html'/'g01';first=read(folder/'FIRST.json');parent=ORIGINAL/MODEL/'direct_initial'/f'page-{PAGE}'
        capture=read(parent/'RESULT.json');errors=read(parent/'CONSTRAINTS.json')['groups']['g01']
        repair=dict(previous_output=first['payload'],source_geometry_deviations=errors,coordinate_units='viewport xyxy',score_used=False)
        body,images,_=build(MODEL,case,group,'html',repair,Path(capture['folder'])/'render/GeneratedScreen.png')
        oldevents=[json.loads(s) for s in (folder/'requests.jsonl').read_text().splitlines()]
        starts=[e for e in oldevents if e['event']=='started' and e['logical_call']==LOGICAL]
        assert len(starts)==1
        prior=read(folder/'STOP.json');assert prior['http_status']==400 and "'code': '1210'" in prior['message'] and prior['outcome']=='other'
        oldrequest=read(starts[0]['request_file']);cap=oldrequest['max_output_tokens'];wire=wire_body(body,cap)
        assert digest(wire)==oldrequest['body_sha256'] and images==oldrequest['images']
        files=[manifest,folder/'STOP.json',folder/'requests.jsonl',Path(starts[0]['request_file']),Path(__file__).resolve()]
        files += [Path(__file__).with_name(n) for n in ['length_client_v1.py','length_transport_v1.py','length_policy_v1.py','ablation_factorial_v2.py']]
        protocol=OUT/'PROTOCOL.json'
        if not protocol.exists():save(protocol,dict(models=[MODEL],pages=[PAGE],length_ladders=LADDERS,input_bindings={str(f):sha(f) for f in files},authorization='User: API problems first retry. Diagnose only this observed generic parameter error with identical task, endpoint, model and cap. Original attempt plus at most2 diagnostic attempts; no policy/credential bypass.',original_request_id=starts[0]['request_id'],original_body_sha256=digest(wire)))
        client=Client(OUT,MODEL,protocol,system_proxy());status='diagnostic_exhausted';raw=None
        try:
            for physical in [2,3]:
                existing=client.events();used=[e for e in existing if e['event']=='started']
                ends=[e for e in existing if e['event'] in ['completed','failed']]
                if ends and ends[-1]['outcome'] in ['success','output_length']:status='recoverable';break
                if physical<=len(used)+1:continue
                client.check(LOGICAL,body)
                ident=str(uuid.uuid4());calls=OUT/'calls';calls.mkdir(exist_ok=True);stem=f'{physical:03d}-{LOGICAL}-budget{cap}-{ident[:8]}'
                req=calls/(stem+'.request.json');save(req,dict(oldrequest,physical_attempt=physical,diagnostic_original_request_id=starts[0]['request_id']))
                base=dict(request_id=ident,stage=LOGICAL+f'-budget{cap}',logical_call=LOGICAL,model=MODEL,body_sha256=digest(wire),wire_max_tokens=cap,budget_tier=0,physical_attempt=physical,request_file=str(req),diagnostic_original_request_id=starts[0]['request_id'])
                client.event(dict(base,event='started'));begin=time.perf_counter();r=client.transport.raw;r.max_output_tokens=cap;r.stream_deadline=wire['stream_deadline']
                try:
                    text=r.complete(wire['messages'],json_format=True)
                    raw=dict(status='completed',model=r.last_response_model,usage=r.last_usage,transport=r.last_transport,output=[dict(content=[dict(type='output_text',text=text)])])
                    response=calls/(stem+'.response.json');save(response,raw)
                    outcome='success' if raw['model']==MODEL else 'model_mismatch'
                    client.event(dict(base,event='completed',response_file=str(response),response_model=raw['model'],outcome=outcome,usage=raw['usage'],amount_usd=None,wall_seconds=time.perf_counter()-begin))
                    status='recoverable' if outcome=='success' else 'needs_provider_resolution';break
                except Exception as exc:
                    outcome=classify(error=exc,state=r.last_transport);message=str(exc).replace(client.key,'[REDACTED]')
                    same_parameter=getattr(exc,'status_code',None)==400 and "'code': '1210'" in message
                    again=(same_parameter or retryable(exc)) and outcome=='other' and physical<3
                    err=dict(exception=type(exc).__name__,http_status=getattr(exc,'status_code',None),message=message,outcome=outcome,retryable=again,transport=r.last_transport,usage=r.last_usage,amount_usd=None,wall_seconds=time.perf_counter()-begin,response_model=r.last_response_model)
                    ef=calls/(stem+'.error.json');save(ef,dict(err,partial_visible_text=r.last_response_text));client.event(dict(base,event='failed',error_file=str(ef),**err))
                    if outcome=='output_length':status='recoverable';break
                    if again:time.sleep(5);continue
                    if not same_parameter and not retryable(exc):status='needs_provider_resolution'
                    break
        finally:client.close()
        save(OUT/'RESULT.json',dict(status=status,updated_utc=datetime.now(timezone.utc).isoformat(),original_error=str(folder/'STOP.json'),original_request_id=starts[0]['request_id'],unchanged_wire_body_sha256=digest(wire),new_physical_calls=sum(e['event']=='started' for e in client.events()),original_plus_diagnostic_at_most3=True,quality_selection=False))
        print('PARAMETER_DIAGNOSIS',status,flush=True)

if __name__=='__main__':main()
