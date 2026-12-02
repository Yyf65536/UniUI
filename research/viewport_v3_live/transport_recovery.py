"""Use the user's existing macOS CONNECT proxy, with verified official TLS.

Preserve phase-1, carry its three physical attempts in the exact ledger prefix,
and never retry its exhausted page169 stage. Only the three unstarted pages run.
"""
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace
from . import run as base
from .client import Client as OriginalClient, BASE, load_key, save, sha

PREVIOUS=base.OUT
RECOVERY=PREVIOUS.parent/'transport-recovery-1'
PROXY=os.environ.get('UNIUI_EXPECTED_PROXY_URL')


def configured_proxy():
    if not PROXY:
        raise RuntimeError('Set UNIUI_EXPECTED_PROXY_URL to the expected local proxy before this run')
    output=subprocess.check_output(['scutil','--proxy'],text=True)
    fields={}
    for line in output.splitlines():
        if ':' in line:
            k,v=line.split(':',1);fields[k.strip()]=v.strip()
    if fields.get('HTTPSEnable')!='1':raise RuntimeError('SYSTEM_HTTPS_PROXY_DISABLED')
    actual='http://'+fields['HTTPSProxy']+':'+fields['HTTPSPort']
    if actual!=PROXY:raise RuntimeError('SYSTEM_PROXY_CHANGED_REQUIRES_NEW_BINDING')
    return actual


class Client(OriginalClient):
    def __init__(self,root,cap=48):
        import httpx2
        from openai import OpenAI
        self.root=Path(root);self.cap=cap;self.key=load_key();self.causes=[]
        api=OpenAI(api_key=self.key,base_url=BASE,max_retries=0,
            http_client=httpx2.Client(proxy=configured_proxy(),trust_env=False,follow_redirects=False,
                verify=True,timeout=httpx2.Timeout(300,connect=30)))
        def create(**kwargs):
            self.causes=[]
            try:return api.responses.create(**kwargs)
            except Exception as exc:
                seen=set();cause=exc
                while cause is not None and id(cause) not in seen:
                    seen.add(id(cause));self.causes.append({'type':type(cause).__name__,'message':str(cause).replace(self.key,'[REDACTED]')})
                    cause=cause.__cause__ or cause.__context__
                raise
        self.api=SimpleNamespace(responses=SimpleNamespace(create=create),close=api.close)

    def event(self,value):
        if value['event']=='failed':value['exception_chain']=self.causes
        value['transport']='macOS configured HTTP CONNECT proxy; official HTTPS origin; TLS verify on'
        super().event(value)


def init():
    base.verify()
    progress=base.read(PREVIOUS/'PROGRESS.json')
    if progress['status']!='stopped' or progress['pid'] is not None:raise RuntimeError('PREVIOUS_NOT_STOPPED')
    events=[json.loads(l) for l in (PREVIOUS/'requests.jsonl').read_text().splitlines()]
    assert len(events)==6 and sum(e['event']=='started' for e in events)==3
    assert all(e['stage']=='p169-shallow1-v1' for e in events)
    assert all(e.get('exception')=='APIConnectionError' and e.get('http_status') is None for e in events if e['event']=='failed')
    configured_proxy()
    RECOVERY.mkdir(parents=True,exist_ok=False)
    for name in ['SOURCES.json','PRESERVED_BEFORE.json','requests.jsonl']:
        (RECOVERY/name).write_bytes((PREVIOUS/name).read_bytes())
    protocol=base.read(PREVIOUS/'PROTOCOL.json')
    protocol.update(created_utc=base.now(),recovery='system transport adapter only; remaining three unstarted pages',
        historical_physical_attempts=3,failed_page_not_retried='169',proxy=PROXY,tls_verification=True,
        previous_artifacts={str(p):sha(p) for p in PREVIOUS.rglob('*') if p.is_file()},
        previous_ledger_bytes=(PREVIOUS/'requests.jsonl').stat().st_size,
        previous_ledger_sha256=sha(PREVIOUS/'requests.jsonl'))
    protocol['implementation_bindings'][str(Path(__file__).resolve())]=sha(__file__)
    save(RECOVERY/'PROTOCOL.json',protocol)
    save(RECOVERY/'PROGRESS.json',{'status':'prepared','pid':None,'pages':{
        '169':{'page':'169','status':'transport_failed','attempts':3,'model_output_available':False,
               'provider_outcome':'unknown','usage':None,'reason':'historical direct-transport attempts exhausted; not retried'}}})
    save(RECOVERY/'TRANSPORT_DIAGNOSIS.json',{'direct_dns_observed':['31.13.91.6','2a03:2880:f10e:83:face:b00c:0:25de'],
        'direct_curl_error':'certificate hostname mismatch (exit60); certificate verification never disabled',
        'configured_system_proxy':PROXY,'credential_free_https_probe_status':401,
        'origin':BASE,'key_sent_to_third_party_gateway':False,
        'note':'CONNECT tunnel to official hostname with verified TLS; original failed request outcomes/usage remain unknown'})


def run():
    protocol=base.read(RECOVERY/'PROTOCOL.json')
    for p,digest in protocol['previous_artifacts'].items():
        if sha(p)!=digest:raise RuntimeError('PREVIOUS_ARTIFACT_CHANGED:'+p)
    ledger=(RECOVERY/'requests.jsonl').read_bytes()
    import hashlib
    if hashlib.sha256(ledger[:protocol['previous_ledger_bytes']]).hexdigest()!=protocol['previous_ledger_sha256']:
        raise RuntimeError('HISTORICAL_LEDGER_PREFIX_CHANGED')
    base.OUT=RECOVERY;base.Client=Client;base.run()

if __name__=='__main__':
    import sys
    {'init':init,'run':run}[sys.argv[1]]()
