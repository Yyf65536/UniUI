"""One explicitly authorized service epoch after verified account funding.

Prior attempts are immutable and remain in accounting. A funded continuation
uses a linked child ledger only for calls previously denied for balance; this
is never used to bypass policy, change models, or resample accepted outputs.
"""
from pathlib import Path
from viewport_v4.common import read,save,sha
from .length_client_v2 import Client as Base,wire_body,digest
from .length_policy_v2 import LADDERS

class Client(Base):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        proof=self.protocol['funding_recovery']['health_check']
        assert read(proof)['status']=='provider_available'
        assert sha(proof)==self.protocol['funding_recovery']['health_check_sha256']
        self.proxy=args[3] if len(args)>3 else kwargs.get('proxy')

    def events(self):
        events=super().events()
        epoch=self.root/'verified-funding-epoch1'
        if epoch.exists():
            import json
            for f in epoch.glob('*/requests.jsonl'):events += [json.loads(s) for s in f.read_text().splitlines()]
        return events

    def call(self,stage,body,images,start_tier=0):
        original=super().events()
        failures=[e for e in original if e.get('logical_call')==stage and e['event']=='failed' and e.get('http_status')==403 and 'insufficient_balance' in e.get('message','')]
        if not failures:return super().call(stage,body,images,start_tier)
        denied=failures[-1];cap=denied['wire_max_tokens'];request=read(denied['request_file'])
        assert digest(wire_body(body,cap))==denied['body_sha256'],'FUNDED_RETRY_BODY_CHANGED'
        assert request['images']==images,'FUNDED_RETRY_IMAGES_CHANGED'
        tier=LADDERS[self.model].index(cap)
        folder=self.root/'verified-funding-epoch1'/stage
        folder.mkdir(parents=True,exist_ok=True)
        marker=folder/'RECOVERY_LINK.json'
        link=dict(original_balance_request_ids=[e['request_id'] for e in failures],original_logical_call=stage,
            unchanged_wire_body_sha256=denied['body_sha256'],verified_funding=self.protocol['funding_recovery'],
            prior_attempts_retained=True,new_service_epoch=1,max_transient_attempts_per_budget_tier=3,
            authorization='User explicitly requested continuation after funding, then both provider checks succeeded. This is one externally recovered service epoch; no further epoch is automatic.')
        if marker.exists():assert read(marker)==link
        else:save(marker,link)
        child=Base(folder,self.model,self.manifest,self.proxy)
        try:return child.call(stage,body,images,max(start_tier,tier))
        finally:child.close()
