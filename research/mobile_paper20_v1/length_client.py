"""Resumable ledger: length tiers, transport attempts and schema repairs are distinct.

Never continue partial JSON. Each length tier restarts the unchanged task; the
first complete response is returned. No metric or render quality enters retry.
"""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import hashlib, json, os, time, uuid, fcntl
from viewport_v4.common import read, save, sha
from viewport_v3_live.client import StopRun, TerminalBatch
from paper_pipeline_v1.clients import OfficialClient as CredentialsOfficial
from paper_pipeline_v1_1.legacy_client import LegacyClient as CredentialsLegacy
from paper_pipeline_v1.requests import official_body, legacy_messages
from .length_policy import LADDERS, stream_deadline_seconds, classify
from .length_transport import BudgetChatClient
def retryable(error):
    return type(error).__name__ in ('APIConnectionError', 'APITimeoutError') and getattr(error, 'status_code', None) is None


def retry_delay(error, index):
    return (5, 15)[index]



def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def wire_body(body, cap):
    # Frozen canonical schema adapter still expects 16K. Conversion is lossless;
    # the new budget is attached afterwards and included in the full wire hash.
    canonical = deepcopy(body)
    canonical['max_output_tokens'] = 16384
    if body['model'].startswith('gpt-'):
        wire = official_body(canonical)
        wire['max_output_tokens'] = cap
        return wire
    return dict(model=body['model'], messages=legacy_messages(canonical), max_tokens=cap,
                reasoning_effort='low', stream=True, response_format={'type':'json_object'},
                request_timeout=180, stream_deadline=stream_deadline_seconds(body['model'], cap))


class Client:
    def __init__(self, root, model, manifest, proxy=None):
        self.root, self.model, self.manifest = Path(root), model, Path(manifest)
        self.root.mkdir(parents=True, exist_ok=True)
        self.protocol = read(self.manifest); self.manifest_sha = sha(self.manifest)
        assert self.protocol['length_ladders'] == LADDERS
        assert model in self.protocol['models']
        self.lock = (self.root/'client.lock').open('a')
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.official = model.startswith('gpt-')
        if self.official:
            self.transport = CredentialsOfficial(self.root, model, 100000, proxy)
        else:
            self.transport = CredentialsLegacy(self.root, model, 100000)
            # Same underlying credential-isolated SDK connection; only the local
            # budget validator/deadline implementation changes in this version.
            self.transport.raw.__class__ = BudgetChatClient
        self.key = self.transport.key

    def close(self):
        self.transport.close()
        self.lock.close()

    def events(self):
        f = self.root/'requests.jsonl'
        return [json.loads(s) for s in f.read_text().splitlines()] if f.exists() else []

    def event(self, value):
        value = dict(value, timestamp_utc=datetime.now(timezone.utc).isoformat())
        with (self.root/'requests.jsonl').open('a') as f:
            f.write(json.dumps(value, ensure_ascii=False, allow_nan=False)+'\n'); f.flush(); os.fsync(f.fileno())

    def check(self, stage, body):
        if sha(self.manifest) != self.manifest_sha:
            raise StopRun('PROTOCOL_DRIFT')
        if body['model'] != self.model or not any(stage.startswith('p'+p+'-') for p in self.protocol['pages']):
            raise StopRun('OUTSIDE_FROZEN_SCOPE')
        for f, h in self.protocol['input_bindings'].items():
            if sha(f) != h: raise StopRun('INPUT_DRIFT:'+f)
        for f, h in self.protocol['implementation_bindings'].items():
            if sha(f) != h: raise StopRun('IMPLEMENTATION_DRIFT:'+f)
        if (self.root/'STOP.json').exists() or (self.root.parent/'PROVIDER_STOP.json').exists(): raise StopRun('PRIOR_PROVIDER_STOP')
        events = self.events()
        closed = {e['request_id'] for e in events if e['event'] in ('completed','failed')}
        if any(e['event']=='started' and e['request_id'] not in closed for e in events):
            raise StopRun('INFLIGHT_OR_UNKNOWN_PREVIOUS_REQUEST')

    def reserve(self, base):
        # One root and ledger per model, shared by every arm, correction and tier.
        events = self.events()
        starts = [e for e in events if e['event']=='started']
        if len(starts) >= self.protocol['physical_caps'][self.model]:
            raise StopRun('MODEL_PHYSICAL_CAP')
        if base['logical_call'] not in {e['logical_call'] for e in starts} and len({e['logical_call'] for e in starts}) >= self.protocol['logical_caps'][self.model]:
            raise StopRun('MODEL_LOGICAL_CAP')
        self.event(dict(base,event='started'))

    def call(self, stage, body, images, start_tier=0):
        self.check(stage, body)
        for tier, cap in enumerate(LADDERS[self.model]):
            if tier < start_tier: continue
            wire = wire_body(body, cap); request_hash = digest(wire)
            tag = stage+'-budget'+str(cap)
            for attempt in range(1, 4):
                prior = [e for e in self.events() if e['stage']==tag]
                starts = [e for e in prior if e['event']=='started']
                if any(e['body_sha256'] != request_hash for e in starts): raise StopRun('RETRY_BODY_CHANGED')
                terminal = [e for e in prior if e['event'] in ('completed','failed')]
                if terminal:
                    last = terminal[-1]
                    if last['outcome']=='output_length': break
                    if last['event']=='completed':
                        raw=read(last['response_file'])
                        return self.extract(raw), raw
                    if not last.get('retryable') or len(starts)>=3:
                        raise StopRun('PRIOR_TERMINAL_FAILURE')
                if attempt <= len(starts): continue
                self.check(stage, body)
                ident=str(uuid.uuid4()); dest=self.root/'calls';dest.mkdir(exist_ok=True)
                stem=f'{len([e for e in self.events() if e["event"]=="started"])+1:03d}-{tag}-{ident[:8]}'
                req=dest/(stem+'.request.json')
                prompt = ([c['text'] for m in wire['input'] for c in m['content'] if c['type']=='input_text'] if self.official
                          else [c['text'] for m in wire['messages'] for c in m['content'] if 'text' in c])
                save(req,dict(model=self.model, endpoint='https://api.openai.com/v1/responses' if self.official else 'https://gateway.example.invalid/v1/chat/completions',
                    prompt=prompt,images=images,max_output_tokens=cap,body_sha256=request_hash,
                    reasoning_effort='low',sdk_retries=0,logical_call=stage,budget_tier=tier,physical_attempt=attempt,
                    stream_deadline=None if self.official else wire['stream_deadline']))
                base=dict(request_id=ident,stage=tag,logical_call=stage,model=self.model,body_sha256=request_hash,
                          wire_max_tokens=cap,budget_tier=tier,physical_attempt=attempt,request_file=str(req))
                self.reserve(base); start=time.perf_counter();raw=None
                try:
                    if self.official:
                        raw=self.transport.api.responses.create(**wire,timeout=max(300,stream_deadline_seconds(self.model,cap))).model_dump(mode='json')
                    else:
                        r=self.transport.raw;r.max_output_tokens=cap;r.stream_deadline=wire['stream_deadline']
                        text=r.complete(wire['messages'],json_format=True)
                        raw=dict(status='completed',model=r.last_response_model,usage=r.last_usage,transport=r.last_transport,
                                 output=[dict(content=[dict(type='output_text',text=text)])])
                except Exception as error:
                    r=None if self.official else self.transport.raw
                    state={} if r is None else r.last_transport
                    outcome=classify(error=error,state=state,cap=cap,usage=None if r is None else r.last_usage)
                    can_retry=outcome=='other' and retryable(error)
                    err=dict(exception=type(error).__name__,http_status=getattr(error,'status_code',None),
                        message=str(error).replace(self.key,'[REDACTED]'),outcome=outcome,retryable=can_retry,
                        transport=state,usage=None if r is None else r.last_usage,amount_usd=None,
                        wall_seconds=time.perf_counter()-start,response_model=None if r is None else r.last_response_model)
                    errorfile=dest/(stem+'.error.json');save(errorfile,dict(err,partial_visible_text=None if r is None else r.last_response_text))
                    self.event(dict(base,event='failed',error_file=str(errorfile),**err))
                    if outcome=='output_length': break
                    if can_retry and attempt<3: time.sleep(min(60,retry_delay(error,attempt-1)));continue
                    save(self.root/'STOP.json',dict(stage=stage,**err))
                    save(self.root.parent/'PROVIDER_STOP.json',dict(model=self.model,stage=stage,**err))
                    raise StopRun('PROVIDER_STOP:'+outcome) from None
                f=dest/(stem+'.response.json');save(f,raw)
                outcome=classify(raw=raw,state=raw.get('transport'),cap=cap)
                refusals=[c for m in raw.get('output',[]) for c in m.get('content',[]) if c.get('type')=='refusal']
                actual=raw.get('model');expected=self.model if self.model!='deepseek-v4.1-flash' else 'deepseek-v4.1-flash-1017'
                if refusals: outcome='policy_refusal'
                elif actual!=expected: outcome='model_mismatch'
                elif outcome=='other': outcome='success' if raw.get('status')=='completed' and self.extract(raw).strip() else 'unexpected_terminal'
                self.event(dict(base,event='completed',response_file=str(f),response_model=actual,outcome=outcome,
                                usage=raw.get('usage'),amount_usd=None,wall_seconds=time.perf_counter()-start))
                if outcome=='output_length': break
                if outcome!='success':
                    save(self.root/'STOP.json',dict(stage=stage,outcome=outcome,response_file=str(f)))
                    save(self.root.parent/'PROVIDER_STOP.json',dict(model=self.model,stage=stage,outcome=outcome,response_file=str(f)))
                    raise StopRun(outcome)
                return self.extract(raw), raw
            else: raise StopRun('TRANSPORT_ATTEMPTS_EXHAUSTED')
            self.event(dict(event='length_escalation',stage=tag,logical_call=stage,model=self.model,
                            from_cap=cap,to_cap=LADDERS[self.model][tier+1] if tier+1<len(LADDERS[self.model]) else None))
        raise TerminalBatch('OUTPUT_LENGTH_HARD_CEILING_REACHED')

    @staticmethod
    def extract(raw):
        return ''.join(c['text'] for m in raw.get('output',[]) for c in m.get('content',[]) if c.get('type')=='output_text')
