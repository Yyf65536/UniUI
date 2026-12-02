"""Credential-isolated DeepSeek official transport; frozen generation unchanged.

The call method below is copied from length_client_v2 with only the endpoint
receipt, provider provenance and documented official response-alias guard.
"""
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
import json, os, stat, time, uuid
from copy import deepcopy
from .schema import decode_text
from openai import OpenAI, DefaultHttpxClient
from viewport_v4.common import read, save, sha
from viewport_v3_live.client import StopRun, TerminalBatch
from html_generation_v5.length_policy_v2 import LADDERS, stream_deadline_seconds
from html_generation_v5.length_transport_v1 import BudgetChatClient
from html_generation_v5.length_client_v2 import digest, wire_body as original_wire_body
from html_generation_v5.clients_v20 import retry_delay
from html484_deepseek_v1.client import Client as FrozenClient, classify, retryable

MODEL = 'deepseek-v4.1-flash'
WIRE_MODEL = 'deepseek-flash'
VERSION = 'deepseek-v4.1-flash-1017'
RESPONSE_MODEL = 'deepseek-flash'
BASE = 'https://api.deepseek.com'
ENDPOINT = BASE + '/responses'
CREDENTIALS = Path('$HOME/.config/deepseek/official.env')


def credentials():
    mode = CREDENTIALS.stat()
    assert stat.S_ISREG(mode.st_mode) and mode.st_uid == os.getuid()
    assert mode.st_mode & 0o077 == 0, 'OFFICIAL_KEY_FILE_MUST_BE_OWNER_ONLY'
    values = {}
    for line in CREDENTIALS.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#'):
            name, value = line.split('=', 1)
            values[name.strip()] = value.strip()
    assert values.get('DEEPSEEK_BASE_URL', BASE) == BASE, 'OFFICIAL_ENDPOINT_ONLY'
    key = values['DEEPSEEK_API_KEY']
    assert key and not any(c.isspace() for c in key), 'INVALID_KEY_FORMAT'
    return key


def wire_body(body, cap):
    assert body['model']==MODEL
    value=deepcopy(body)
    from .schema import native_schema,prune_unused_definitions
    value['text']['format']['schema']=prune_unused_definitions(native_schema(value['text']['format']['schema']))
    value.update(model=WIRE_MODEL,max_output_tokens=cap,stream=True,tools=[],tool_choice='none')
    assert value['reasoning']=={'effort':'low'} and value['text']['format']['type']=='json_schema'
    return value


class AliasCompletions:
    """Adapt only the provider alias; reuse the frozen streaming implementation."""
    def __init__(self, sdk):
        assert str(sdk.base_url).rstrip('/') == BASE, 'OFFICIAL_ENDPOINT_ONLY'
        self.sdk = sdk

    def create(self, **kwargs):
        assert kwargs['model'] == MODEL
        assert kwargs['reasoning_effort'] == 'low'
        assert kwargs['extra_body'] == {'thinking': {'type': 'enabled'}}
        kwargs['model'] = WIRE_MODEL
        return self.sdk.chat.completions.create(**kwargs)


class Client(FrozenClient):
    def __init__(self, root, model, manifest, proxy=None):
        assert model == MODEL, 'ONLY_DEEPSEEK_AUTHORIZED'
        assert proxy is None, 'EXPLICIT_PROXY_OVERRIDE_NOT_AUTHORIZED'
        protocol = read(manifest)
        assert protocol['models'] == [MODEL] and protocol['length_ladders'] == LADDERS
        supplement = Path(protocol['official_protocol'])
        assert protocol['input_bindings'][str(supplement)] == sha(supplement)
        official = read(supplement)
        assert official['endpoint'] == ENDPOINT and official['wire_model'] == WIRE_MODEL
        assert official['expected_response_model'] == RESPONSE_MODEL
        self.run_root = Path(protocol['run_root'])
        self.root = Path(root); self.root.mkdir(parents=True, exist_ok=True)
        self.model = model; self.manifest = Path(manifest); self.protocol = protocol
        self.manifest_sha = sha(self.manifest)
        # This legacy flag selects Responses versus Chat Completions, not vendor.
        self.official = False
        self.key = credentials()
        sdk = OpenAI(api_key=self.key, base_url=BASE, max_retries=0, timeout=180,
                     admin_api_key='', organization='', project='', webhook_secret='',
                     default_headers={'Authorization': 'Bearer ' + self.key},
                     http_client=DefaultHttpxClient(follow_redirects=False))
        self.sdk=sdk
        self.transport=SimpleNamespace(close=sdk.close)
        self.official=True

    def complete(self,wire):
        self.last_usage=self.last_response_model=None
        self.last_response_text='';self.last_transport=dict(chunks=0,finish_reason=None,reasoning_chars=0,stream=True)
        started=time.monotonic();parts=[];final=None;last_sequence=-1
        limit=stream_deadline_seconds(MODEL,wire['max_output_tokens'])
        stream=self.sdk.responses.create(**wire,timeout=180)
        try:
            for event in stream:
                if time.monotonic()-started>limit:raise TimeoutError('RESPONSES_STREAM_DEADLINE')
                self.last_transport['chunks']+=1
                seq=getattr(event,'sequence_number',None)
                if seq is not None:
                    if seq<=last_sequence:raise RuntimeError('REPEATED_OR_UNORDERED_SSE_EVENT')
                    last_sequence=seq
                typ=event.type
                if typ=='response.output_text.delta':
                    parts.append(event.delta)
                    self.last_response_text=''.join(parts)
                elif typ=='response.reasoning_text.delta':self.last_transport['reasoning_chars']+=len(event.delta)
                elif typ in ('response.completed','response.incomplete','response.failed'):
                    value=event.response.model_dump(mode='json')
                    self.last_usage=value.get('usage');self.last_response_model=value.get('model')
                    final={k:v for k,v in value.items() if k not in ('output',)}
                    final['output']=[m for m in value.get('output',[]) if m.get('type')=='message']
                    if any(m.get('type') not in ('message','reasoning') for m in value.get('output',[])):
                        raise RuntimeError('UNREQUESTED_TOOL_OUTPUT')
                    full=self.extract(final)
                    if full!=self.last_response_text:raise RuntimeError('DELTA_FINAL_TEXT_MISMATCH')
                    self.last_transport['finish_reason']='length' if (value.get('incomplete_details') or {}).get('reason')=='max_output_tokens' else 'stop' if typ=='response.completed' else typ
                elif typ=='error':raise RuntimeError('RESPONSES_STREAM_ERROR:'+str(getattr(event,'code',None)))
        finally:
            stream.close();self.last_transport['elapsed_seconds']=time.monotonic()-started
        if final is None:raise RuntimeError('MISSING_TERMINAL_RESPONSE_EVENT')
        final['transport']=self.last_transport
        return final

    def check(self,stage,body):
        from mobile_feedback_v2_format.window import require_dispatch
        super().check(stage,body);require_dispatch()

    def event(self, value):
        from mobile_feedback_v2_format.window import require_dispatch
        if value.get('event')=='started':require_dispatch(value['wire_max_tokens'])
        if value.get('outcome')=='policy_refusal':save(self.run_root/'PROVIDER_STOP.json',dict(outcome='policy_refusal',stage=value.get('stage')))
        return super().event(dict(value, provider='deepseek_official', endpoint=ENDPOINT,
                                  wire_model=WIRE_MODEL))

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
                        return decode_text(self.extract(raw),body['text']['format']['schema']), raw
                    if not last.get('retryable') or len(starts)>=3:
                        raise StopRun('PRIOR_TERMINAL_FAILURE')
                if attempt <= len(starts): continue
                self.check(stage, body)
                ident=str(uuid.uuid4()); dest=self.root/'calls';dest.mkdir(exist_ok=True)
                stem=f'{len([e for e in self.events() if e["event"]=="started"])+1:03d}-{tag}-{ident[:8]}'
                req=dest/(stem+'.request.json')
                prompt = ([c['text'] for m in wire['input'] for c in m['content'] if c['type']=='input_text'] if self.official
                          else [c['text'] for m in wire['messages'] for c in m['content'] if 'text' in c])
                save(req,dict(model=self.model, endpoint=ENDPOINT, provider='deepseek_official', wire_model=WIRE_MODEL,
                    prompt=prompt,images=images,max_output_tokens=cap,body_sha256=request_hash,native_schema=wire['text']['format']['schema'],
                    reasoning_effort='low',sdk_retries=0,logical_call=stage,budget_tier=tier,physical_attempt=attempt,
                    stream_deadline=None if self.official else wire['stream_deadline']))
                base=dict(request_id=ident,stage=tag,logical_call=stage,model=self.model,body_sha256=request_hash,
                          wire_max_tokens=cap,budget_tier=tier,physical_attempt=attempt,request_file=str(req))
                self.event(dict(base,event='started')); start=time.perf_counter();raw=None
                try:
                    if self.official:
                        raw=self.complete(wire)
                    else:
                        r=self.transport.raw;r.max_output_tokens=cap;r.stream_deadline=wire['stream_deadline']
                        text=r.complete(wire['messages'],json_format=True)
                        raw=dict(status='completed',model=r.last_response_model,usage=r.last_usage,transport=r.last_transport,
                                 output=[dict(content=[dict(type='output_text',text=text)])])
                except Exception as error:
                    r=self if self.official else self.transport.raw
                    state={} if r is None else r.last_transport
                    outcome=classify(error=error,state=state)
                    can_retry=outcome=='other' and retryable(error)
                    err=dict(exception=type(error).__name__,http_status=getattr(error,'status_code',None),
                        message=str(error).replace(self.key,'[REDACTED]'),outcome=outcome,retryable=can_retry,
                        transport=state,usage=None if r is None else r.last_usage,amount_usd=None,
                        wall_seconds=time.perf_counter()-start,response_model=None if r is None else r.last_response_model)
                    errorfile=dest/(stem+'.error.json');save(errorfile,dict(err,partial_visible_text=None if r is None else r.last_response_text))
                    self.event(dict(base,event='failed',error_file=str(errorfile),**err))
                    if outcome=='output_length': break
                    if can_retry and attempt<3: time.sleep(min(60,retry_delay(error,attempt-1)));continue
                    save(self.root/'STOP.json',dict(stage=stage,**err));raise StopRun('PROVIDER_STOP:'+outcome) from None
                f=dest/(stem+'.response.json');save(f,raw)
                outcome=classify(raw=raw,state=raw.get('transport'))
                refusals=[c for m in raw.get('output',[]) for c in m.get('content',[]) if c.get('type')=='refusal']
                actual=raw.get('model');expected=RESPONSE_MODEL
                if refusals: outcome='policy_refusal'
                elif actual!=expected: outcome='model_mismatch'
                elif outcome=='other': outcome='success' if raw.get('status')=='completed' and self.extract(raw).strip() else 'unexpected_terminal'
                self.event(dict(base,event='completed',response_file=str(f),response_model=actual,outcome=outcome,
                                usage=raw.get('usage'),amount_usd=None,wall_seconds=time.perf_counter()-start))
                if outcome=='output_length': break
                if outcome!='success':
                    save(self.root/'STOP.json',dict(stage=stage,outcome=outcome,response_file=str(f)));raise StopRun(outcome)
                return decode_text(self.extract(raw),body['text']['format']['schema']), raw
            else: raise StopRun('TRANSPORT_ATTEMPTS_EXHAUSTED')
            self.event(dict(event='length_escalation',stage=tag,logical_call=stage,model=self.model,
                            from_cap=cap,to_cap=LADDERS[self.model][tier+1] if tier+1<len(LADDERS[self.model]) else None))
        raise TerminalBatch('OUTPUT_LENGTH_HARD_CEILING_REACHED')
