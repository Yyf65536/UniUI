"""Versioned output-budget adapter, preserving strict DSL and retry semantics.

The request ledger and retry identity bind the resolved wire budget. Accept the
already observed DeepSeek 1017 reported snapshot while preserving exact raw IDs.
No changes to frozen v1, its shared transport, or concurrent HTML experiments.
"""
import json,hashlib,uuid,time,re
from pathlib import Path
from viewport_v3_live.client import save,sha,load_key,StopRun,TerminalBatch
from viewport_v4.common import ROOT,now
from .policy import default_output_tokens, stream_deadline_seconds, model_policy
from .diagnostics import classify_terminal

class LegacyClient:
 def __init__(self,root,model,cap=40):
  from local_pilot import credentials_from_legacy
  from .transport import BudgetChatClient
  cfg=credentials_from_legacy(ROOT.parent/'expo_pipeline.py')
  assert cfg['api_key']!=load_key(),'CREDENTIAL_SEPARATION'
  assert cfg['base_url'].rstrip('/')=='https://gateway.example.invalid/v1','LEGACY_ENDPOINT_CHANGED'
  assert model in ('glm-5.3-flash','deepseek-v4.1-flash')
  self.root=Path(root);self.model=model;self.cap=cap;self.key=cfg['api_key']
  self.raw=BudgetChatClient(model,**cfg);self.raw.stream=True;self.raw.reasoning_effort='low'
  self.raw.max_output_tokens=default_output_tokens(model);self.raw.request_timeout=180
  self.raw.stream_deadline=stream_deadline_seconds(model,self.raw.max_output_tokens)
 def close(self):self.raw.client.close()
 def events(self):
  p=self.root/'requests.jsonl';return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []
 def event(self,e):
  import os
  e['timestamp_utc']=now()
  with (self.root/'requests.jsonl').open('a') as f:f.write(json.dumps(e,ensure_ascii=False,allow_nan=False)+'\n');f.flush();os.fsync(f.fileno())
 def call(self,stage,body,images):
  import openai
  assert body['model']==self.model
  from .requests import legacy_messages
  messages=legacy_messages(body)
  output_limit=body['max_output_tokens']
  self.raw.max_output_tokens=output_limit
  self.raw.stream_deadline=stream_deadline_seconds(self.model,output_limit)
  wire_identity=dict(model=self.model,messages=messages,max_tokens=output_limit,reasoning_effort='low',stream=True,response_format={'type':'json_object'},request_timeout=180,stream_deadline=self.raw.stream_deadline)
  digest=hashlib.sha256(json.dumps(wire_identity,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
  prompt_digest=hashlib.sha256(json.dumps(messages,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
  for _ in range(3):
   events=self.events();starts=[e for e in events if e['event']=='started'];closed={e['request_id'] for e in events if e['event'] in ('completed','failed')}
   if any(e['request_id'] not in closed for e in starts):raise StopRun('INFLIGHT_PREVIOUS_REQUEST')
   if (self.root/'STOP.json').exists():raise StopRun('PROVIDER_STOP_EXISTS')
   if len(starts)>=self.cap:raise StopRun('PHYSICAL_CAP')
   attempts=[e for e in starts if e['stage']==stage]
   if len(attempts)>=3:raise StopRun('CONNECTION_ATTEMPTS_EXHAUSTED')
   if any(e['stage']==stage and e['event']=='completed' for e in events):raise StopRun('REPLAY_COMPLETED_STAGE_LOCALLY')
   if any(e['body_sha256']!=digest for e in attempts):raise StopRun('RETRY_BODY_CHANGED')
   ident=str(uuid.uuid4());stem=f'{len(starts)+1:03d}-{stage}-{ident[:8]}';dest=self.root/'calls';dest.mkdir(exist_ok=True)
   req=dest/(stem+'.request.json');save(req,{'model':self.model,'endpoint':'https://gateway.example.invalid/v1/chat/completions',
    'prompt':[b['text'] for m in messages for b in m['content'] if 'text'in b],'images':images,'body_sha256':digest,
    'max_output_tokens':output_limit,'max_tokens':output_limit,'wire_parameter':'max_tokens','prompt_sha256':prompt_digest,'request_timeout':180,'stream_deadline':self.raw.stream_deadline,'stream':True,'reasoning_effort':'low','sdk_retries':0,'response_format':{'type':'json_object'},'schema_enforcement':'provider JSON syntax mode plus local strict semantic validation'})
   base={'request_id':ident,'stage':stage,'model':self.model,'body_sha256':digest,'wire_max_tokens':output_limit,'prompt_sha256':prompt_digest,'request_file':str(req)}
   self.event(dict(base,event='started'));start=time.perf_counter()
   try:text=self.raw.complete(messages,json_format=True)
   except Exception as exc:
    status=getattr(exc,'status_code',None);transport=isinstance(exc,(openai.APIConnectionError,openai.APITimeoutError)) and status is None
    state=self.raw.last_transport;length=state.get('finish_reason')=='length'
    error={'exception':type(exc).__name__,'http_status':status,'message':str(exc).replace(self.key,'[REDACTED]'),
      'usage':self.raw.last_usage,'amount_usd':None,'transport':state,'response_model':self.raw.last_response_model,
      'provider_outcome':'observed_length_terminal' if length else 'unknown' if transport else 'error_terminal',
      'wall_seconds':time.perf_counter()-start}
    error['length_diagnostic']=classify_terminal(output_limit,state,self.raw.last_usage,str(exc))
    rawfile=dest/(stem+'.error.json');save(rawfile,dict(error,partial_visible_text=self.raw.last_response_text))
    self.event(dict(base,event='failed',error_file=str(rawfile),**error))
    if length:raise TerminalBatch('LENGTH_TERMINAL_NO_RETRY') from None
    if transport and len(attempts)<2:time.sleep([5,15][len(attempts)]);continue
    save(self.root/'STOP.json',dict(stage=stage,**error));raise StopRun('PROVIDER_ERROR_STOP') from None
   raw={'status':'completed','model':self.raw.last_response_model,'usage':self.raw.last_usage,'transport':self.raw.last_transport,
      'output':[{'content':[{'type':'output_text','text':text}]}]}
   response=dest/(stem+'.response.json');save(response,raw)
   self.event(dict(base,event='completed',response_file=str(response),response_model=self.raw.last_response_model,usage=self.raw.last_usage,
                  amount_usd=None,wall_seconds=time.perf_counter()-start))
   actual=self.raw.last_response_model or ''
   if actual not in model_policy(self.model)[1]:
    save(self.root/'STOP.json',{'stage':stage,'reason':'unrecognized_response_model','actual':actual});raise StopRun('RESPONSE_MODEL_STOP')
   if re.search(r'(?i)^(?:sorry[, ]*)?(?:i cannot|i can.t|unable to).*(?:policy|permission|access)',text.strip()):
    save(self.root/'STOP.json',{'stage':stage,'reason':'explicit_provider_denial','response_file':str(response)});raise StopRun('PROVIDER_DENIAL_STOP')
   return text,raw
  raise StopRun('CONNECTION_ATTEMPTS_EXHAUSTED')
