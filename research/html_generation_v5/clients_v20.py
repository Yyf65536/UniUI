"""Explicit V20 transient retries; same policy and separate logical slots per arm."""
import hashlib,json,time,uuid,re,math
from pathlib import Path
from email.utils import parsedate_to_datetime
from datetime import datetime,timezone
from viewport_v4.common import read,save
from viewport_v3_live.client import StopRun,TerminalBatch
from paper_pipeline_v1.clients import OfficialClient as BaseOfficial
from paper_pipeline_v1.legacy_client import LegacyClient as BaseLegacy
from paper_pipeline_v1.requests import official_body
BASE='https://api.openai.com/v1'


def retryable(exc):
    import openai
    status=getattr(exc,'status_code',None)
    message=str(exc).lower()
    if any(s in message for s in ('insufficient_quota','insufficient balance','content_filter','content_policy','policy violation','sensitive content')):return False
    interrupted_stream=isinstance(exc,RuntimeError) and str(exc) in ('Incomplete chat model response: None','Incomplete chat model response: stop')
    return ((status is None and (isinstance(exc,(openai.APIConnectionError,openai.APITimeoutError,TimeoutError)) or interrupted_stream))
            or status in (408,409,429,500,502,503,504))


def retry_delay(exc,prior_attempts):
    delay=[5,15,30][min(prior_attempts,2)]
    headers=getattr(getattr(exc,'response',None),'headers',{}) or {}
    raw=headers.get('retry-after')
    if raw:
        try: value=float(raw)
        except (ValueError,TypeError):
            try: value=(parsedate_to_datetime(raw)-datetime.now(timezone.utc)).total_seconds()
            except (ValueError,TypeError,OverflowError):value=0
        if math.isfinite(value):delay=max(delay,value)
    return delay


class OfficialClient(BaseOfficial):
    def call(self,stage,body,images):
        import openai
        body = official_body(body)
        if body['model']!=self.expected_model:raise StopRun('MODEL_OUTSIDE_PHASE_PROTOCOL')
        if (self.root/'STOP.json').exists():raise StopRun('RUN_HAS_STOP_RECEIPT')
        data=json.dumps(body,ensure_ascii=False,sort_keys=True)
        body_hash=hashlib.sha256(data.encode()).hexdigest()
        for physical in range(3):
            events=self.events();started=[e for e in events if e['event']=='started']
            closed={e['request_id'] for e in events if e['event'] in ('completed','failed')}
            if any(e['request_id'] not in closed for e in started):raise StopRun('INFLIGHT_OR_UNKNOWN_PREVIOUS_REQUEST')
            if len(started)>=self.cap:raise StopRun('PHYSICAL_CAP')
            attempts=[e for e in started if e['stage']==stage]
            if any(e['stage']==stage and e['event']=='completed' for e in events):
                raise StopRun('COMPLETED_STAGE_MUST_BE_REPLAYED_NOT_RESENT')
            if len(attempts)>=3:raise StopRun('TRANSPORT_ATTEMPT_CAP')
            if attempts and any(e['body_sha256']!=body_hash for e in attempts):raise StopRun('RETRY_BODY_CHANGED')
            ident=str(uuid.uuid4());stem=f'{len(started)+1:03d}-{stage}-{ident[:8]}'
            dest=self.root/'calls';dest.mkdir(exist_ok=True)
            safe={k:v for k,v in body.items() if k!='input'}
            safe['prompt']=[c['text'] for item in body['input'] for c in item['content'] if c['type']=='input_text']
            safe.update(endpoint=BASE+'/responses',images=images,body_sha256=body_hash,sdk_retries=0)
            request_file=dest/(stem+'.request.json');save(request_file,safe)
            base={'request_id':ident,'stage':stage,'model':body['model'],'body_sha256':body_hash,'request_file':str(request_file)}
            self.event(dict(base,event='started'));start=time.perf_counter()
            try:response=self.api.responses.create(**body)
            except Exception as exc:
                status=getattr(exc,'status_code',None)
                transport=status is None and retryable(exc)
                error={'exception':type(exc).__name__,'http_status':status,'message':str(exc).replace(self.key,'[REDACTED]'),
                       'usage':None,'amount_usd':None,'provider_outcome':'unknown' if transport else 'HTTP_error',
                       'wall_seconds':time.perf_counter()-start,'physical_attempt':len(attempts)+1,'retryable':retryable(exc),'retry_after_seconds':retry_delay(exc,len(attempts))}
                save(dest/(stem+'.error.json'),error);self.event(dict(base,event='failed',**error))
                if retryable(exc) and len(attempts)<2:
                    time.sleep(retry_delay(exc,len(attempts)));continue
                save(self.root/'STOP.json',dict(stage=stage,**error));raise StopRun('PROVIDER_ERROR_STOP') from None
            raw=response.model_dump(mode='json');file=dest/(stem+'.response.json');save(file,raw)
            self.event(dict(base,event='completed',response_file=str(file),response_model=raw.get('model'),
                response_status=raw.get('status'),usage=raw.get('usage'),amount_usd=None,wall_seconds=time.perf_counter()-start))
            refusals=[c for item in raw.get('output',[]) for c in item.get('content',[]) if c.get('type')=='refusal']
            if refusals:
                save(self.root/'STOP.json',{'stage':stage,'reason':'provider_refusal','response_file':str(file)})
                raise StopRun('PROVIDER_REFUSAL_STOP')
            if raw.get('model')!=body['model']:
                save(self.root/'STOP.json',{'stage':stage,'reason':'response_model_mismatch','actual':raw.get('model')})
                raise StopRun('RESPONSE_MODEL_MISMATCH')
            if raw.get('status')!='completed':raise TerminalBatch('INCOMPLETE_RESPONSE:'+str(raw.get('incomplete_details')))
            text=''.join(c['text'] for item in raw.get('output',[]) for c in item.get('content',[]) if c.get('type')=='output_text')
            if not text.strip():raise TerminalBatch('EMPTY_RESPONSE')
            return text,raw
        raise StopRun('TRANSPORT_ATTEMPTS_EXHAUSTED')


class LegacyClient(BaseLegacy):
 def __init__(self,root,model,cap=6):
  super().__init__(root,model,cap)
  self.raw.max_output_tokens=32768 if model.startswith('deepseek') else 16384
 def call(self,stage,body,images):
  import openai
  assert body['model']==self.model
  from paper_pipeline_v1.requests import legacy_messages
  messages=legacy_messages(body)
  digest=hashlib.sha256(json.dumps(messages,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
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
    'max_output_tokens':self.raw.max_output_tokens,'stream':True,'reasoning_effort':'low','sdk_retries':0,'response_format':{'type':'json_object'},'schema_enforcement':'provider JSON syntax mode plus local strict semantic validation'})
   base={'request_id':ident,'stage':stage,'model':self.model,'body_sha256':digest,'request_file':str(req)}
   self.event(dict(base,event='started'));start=time.perf_counter()
   try:text=self.raw.complete(messages,json_format=True)
   except Exception as exc:
    status=getattr(exc,'status_code',None);transport=status is None and retryable(exc)
    state=self.raw.last_transport;length=state.get('finish_reason')=='length'
    error={'exception':type(exc).__name__,'http_status':status,'message':str(exc).replace(self.key,'[REDACTED]'),
      'usage':self.raw.last_usage,'amount_usd':None,'transport':state,'response_model':self.raw.last_response_model,
      'provider_outcome':'observed_length_terminal' if length else 'unknown' if transport else 'error_terminal',
      'wall_seconds':time.perf_counter()-start,'retryable':retryable(exc),'retry_after_seconds':retry_delay(exc,len(attempts))}
    rawfile=dest/(stem+'.error.json');save(rawfile,dict(error,partial_visible_text=self.raw.last_response_text))
    self.event(dict(base,event='failed',error_file=str(rawfile),**error))
    if length:raise TerminalBatch('LENGTH_TERMINAL_NO_RETRY') from None
    if retryable(exc) and len(attempts)<2:time.sleep(retry_delay(exc,len(attempts)));continue
    save(self.root/'STOP.json',dict(stage=stage,**error));raise StopRun('PROVIDER_ERROR_STOP') from None
   raw={'status':'completed','model':self.raw.last_response_model,'usage':self.raw.last_usage,'transport':self.raw.last_transport,
      'output':[{'content':[{'type':'output_text','text':text}]}]}
   response=dest/(stem+'.response.json');save(response,raw)
   self.event(dict(base,event='completed',response_file=str(response),response_model=self.raw.last_response_model,usage=self.raw.last_usage,
                  amount_usd=None,wall_seconds=time.perf_counter()-start))
   actual=self.raw.last_response_model or ''
   if not (actual==('deepseek-v4.1-flash-1017' if self.model=='deepseek-v4.1-flash' else self.model)):
    save(self.root/'STOP.json',{'stage':stage,'reason':'unrecognized_response_model','actual':actual});raise StopRun('RESPONSE_MODEL_STOP')
   if re.search(r'(?i)^(?:sorry[, ]*)?(?:i cannot|i can.t|unable to).*(?:policy|permission|access)',text.strip()):
    save(self.root/'STOP.json',{'stage':stage,'reason':'explicit_provider_denial','response_file':str(response)});raise StopRun('PROVIDER_DENIAL_STOP')
   return text,raw
  raise StopRun('CONNECTION_ATTEMPTS_EXHAUSTED')
