"""DeepSeek-only adapter: bounded serving-abort retries, explicit refusal receipts."""
import fcntl,json,os
from datetime import datetime,timezone
from html50_deepseek_v1.client import Client as PreviousClient
from html_generation_v5 import length_client_v2 as transport
from html_generation_v5.length_policy_v2 import classify as original_classify
from html_generation_v5.clients_v20 import retryable as original_retryable
from viewport_v3_live.client import StopRun
from .common import save


def classify(raw=None,error=None,state=None):
    message=str(error or '').lower()
    if 'output data may contain inappropriate content' in message:return 'policy_refusal'
    if getattr(error,'status_code',None) in (401,402,403):return 'credential_balance_permission'
    return original_classify(raw=raw,error=error,state=state)


def retryable(error):
    return ('inference engine abort' in str(error).lower() and 'unknown' in str(error).lower()) or original_retryable(error)


def install():
    # Process-local adapter only; no changes to the frozen transport source.
    transport.classify=classify;transport.retryable=retryable


class Client(PreviousClient):
    def __init__(self,*args,**kwargs):
        install();super().__init__(*args,**kwargs)

    def event(self,value):
        value=dict(value,timestamp_utc=datetime.now(timezone.utc).isoformat())
        with (self.run_root/'accounting.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            f=self.run_root/'ALL_REQUESTS.jsonl'
            events=[json.loads(s) for s in f.read_text().splitlines()] if f.exists() else []
            if value.get('event')=='started':
                starts=[e for e in events if e.get('event')=='started']
                if len(starts)>=self.protocol['physical_cap']:raise StopRun('FROZEN_PHYSICAL_CAP')
                logical={(e['client_folder'],e['logical_call']) for e in starts}
                if (str(self.root),value['logical_call']) not in logical and len(logical)>=self.protocol['logical_cap']:
                    raise StopRun('FROZEN_LOGICAL_CAP')
            transport.Client.event(self,value)
            with f.open('a') as log:
                log.write(json.dumps(dict(value,client_folder=str(self.root)),ensure_ascii=False)+'\n');log.flush();os.fsync(log.fileno())
        if value.get('outcome') in ['credential_balance_permission','model_mismatch','hard_context_limit','provider_budget_limit']:
            save(self.run_root/'PROVIDER_STOP.json',dict(outcome=value['outcome'],stage=value.get('stage'),client_folder=str(self.root)))
        # Refusal terminates this task at its client STOP.json; unrelated
        # dataset pages may continue. No rephrasing or refusal retries.
