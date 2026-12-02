"""DeepSeek-only bounded client; preserves the existing retry/output ladder."""
import fcntl,json,os
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
from html_generation_v5.length_client_v2 import Client as BaseClient
from html_generation_v5.length_policy_v2 import LADDERS,stream_deadline_seconds
from html_generation_v5.length_transport_v1 import BudgetChatClient
from viewport_v3_live.client import StopRun
from viewport_v4.common import ROOT,read,save,sha


class Client(BaseClient):
    def __init__(self,root,model,manifest,proxy=None):
        assert model=='deepseek-v4.1-flash','ONLY_DEEPSEEK_AUTHORIZED'
        protocol=read(manifest)
        assert protocol['models']==[model]
        assert protocol['length_ladders']==LADDERS
        self.run_root=Path(protocol['run_root'])
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.model=model;self.manifest=Path(manifest);self.protocol=protocol;self.manifest_sha=sha(self.manifest);self.official=False
        # This adapter intentionally does not construct the official credential
        # client (nor read its key merely to compare it with the legacy key).
        from local_pilot import credentials_from_legacy
        cfg=credentials_from_legacy(ROOT.parent/'expo_pipeline.py')
        assert cfg['base_url'].rstrip('/')=='https://gateway.example.invalid/v1','LEGACY_ENDPOINT_CHANGED'
        raw=BudgetChatClient(model,**cfg);raw.stream=True;raw.reasoning_effort='low'
        raw.max_output_tokens=LADDERS[model][0];raw.request_timeout=180
        raw.stream_deadline=stream_deadline_seconds(model,raw.max_output_tokens)
        self.key=cfg['api_key'];self.transport=SimpleNamespace(raw=raw,close=raw.client.close)

    def check(self,stage,body):
        if (self.run_root/'PROVIDER_STOP.json').exists():raise StopRun('RUN_PROVIDER_STOP')
        return super().check(stage,body)

    def event(self,value):
        value=dict(value,timestamp_utc=datetime.now(timezone.utc).isoformat())
        lockpath=self.run_root/'accounting.lock'
        with lockpath.open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            f=self.run_root/'ALL_REQUESTS.jsonl'
            events=[json.loads(s) for s in f.read_text().splitlines()] if f.exists() else []
            if value.get('event')=='started':
                starts=[e for e in events if e.get('event')=='started']
                if len(starts)>=self.protocol['physical_cap']:raise StopRun('FROZEN_PHYSICAL_CAP')
                logical={(e['client_folder'],e['logical_call']) for e in starts}
                if (str(self.root),value['logical_call']) not in logical and len(logical)>=self.protocol['logical_cap']:
                    raise StopRun('FROZEN_LOGICAL_CAP')
            super().event(value)
            with f.open('a') as log:
                log.write(json.dumps(dict(value,client_folder=str(self.root)),ensure_ascii=False)+'\n');log.flush();os.fsync(log.fileno())
        if value.get('outcome') in ['credential_balance_permission','policy_refusal','model_mismatch','hard_context_limit','provider_budget_limit']:
            save(self.run_root/'PROVIDER_STOP.json',dict(outcome=value['outcome'],stage=value.get('stage'),client_folder=str(self.root)))
