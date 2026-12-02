"""Minimal new logical service checks after the user's funding-continuation reply."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import fcntl,json
from viewport_v4.common import ROOT,read,save,sha
from viewport_v8.probe import system_proxy
from .length_client_v2 import Client
from .length_policy_v2 import LADDERS

OUT=ROOT/'outputs/html20-ablation-funding-check-v1-20261110'
MODELS=['glm-5.3-flash','deepseek-v4.1-flash']
def main():
    OUT.mkdir(exist_ok=True)
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (OUT/'RESULT.json').exists():print(read(OUT/'RESULT.json')['status']);return
        files=[Path(__file__).resolve()]+[Path(__file__).with_name(n) for n in ['length_client_v2.py','length_policy_v2.py','length_transport_v1.py']]
        save(OUT/'PROTOCOL.json',dict(models=MODELS,pages=['1137'],length_ladders=LADDERS,input_bindings={str(f):sha(f) for f in files},authorization='User selected: 充值后继续全部实验. Verify whether external account funding is effective before resuming any experiment. One minimal new logical check per model, not a fourth retry of an old exhausted experiment.',model_or_evidence_substitution=False))
        def one(model):
            folder=OUT/model;client=Client(folder,model,OUT/'PROTOCOL.json',system_proxy())
            body=dict(model=model,reasoning={'effort':'low'},max_output_tokens=16384,store=False,input=[dict(role='user',content=[dict(type='input_text',text='Return exactly the JSON object {"ok":true}. Do not add other fields or explanations.')])],text=dict(format=dict(type='json_schema',name='funding_service_check',strict=True,schema=dict(type='object',properties={'ok':dict(type='boolean')},required=['ok'],additionalProperties=False))))
            try:
                text,raw=client.call('p1137-funding-service-check',body,[])
                value=json.loads(text);result=dict(model=model,status='available' if value=={'ok':True} else 'unexpected_response',response_model=raw.get('model'))
            except Exception as error:result=dict(model=model,status='unavailable',reason=type(error).__name__+':'+str(error))
            finally:client.close()
            save(folder/'RESULT.json',result);return result
        with ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(one,MODELS))
        status='provider_available' if all(r['status']=='available' for r in rows) else 'funding_not_confirmed_by_api'
        save(OUT/'RESULT.json',dict(status=status,updated_utc=datetime.now(timezone.utc).isoformat(),rows=rows,experiment_outputs_changed=False))
        print(status,rows,flush=True)

if __name__=='__main__':main()
