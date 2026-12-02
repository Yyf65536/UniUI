"""Official-only bounded executor. SDK0, durable ledger, no hidden retries."""
import hashlib
import json
import os
import stat
import time
import uuid
from pathlib import Path
from datetime import datetime, timezone

BASE='https://api.openai.com/v1'
KEY_FILE=Path('$HOME/.config/openai/official.env')


def save(path,value):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_key():
    mode=KEY_FILE.stat()
    if mode.st_uid!=os.getuid() or stat.S_IMODE(mode.st_mode)&0o077:raise RuntimeError('CREDENTIAL_PERMISSIONS')
    cfg=dict(line.split('=',1) for line in KEY_FILE.read_text().splitlines() if line.strip() and not line.startswith('#') and '=' in line)
    if cfg.get('OPENAI_BASE_URL')!=BASE:raise RuntimeError('OFFICIAL_ENDPOINT_REQUIRED')
    key=cfg.get('OPENAI_API_KEY','').strip()
    if not key:raise RuntimeError('MISSING_OFFICIAL_KEY')
    return key


class StopRun(RuntimeError):pass
class TerminalBatch(RuntimeError):pass


class Client:
    def __init__(self,root,cap=48):
        import httpx2
        from openai import OpenAI
        self.root=Path(root);self.cap=cap;self.key=load_key()
        self.api=OpenAI(api_key=self.key,base_url=BASE,max_retries=0,
            http_client=httpx2.Client(trust_env=False,follow_redirects=False,
                timeout=httpx2.Timeout(300,connect=30)))

    def close(self):self.api.close()

    def events(self):
        p=self.root/'requests.jsonl'
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def event(self,value):
        value['timestamp_utc']=datetime.now(timezone.utc).isoformat()
        with (self.root/'requests.jsonl').open('a') as f:
            f.write(json.dumps(value,ensure_ascii=False,allow_nan=False)+'\n');f.flush();os.fsync(f.fileno())

    def call(self,stage,body,images):
        import openai
        if body['model']!='gpt-5.6-terra':raise StopRun('MODEL_OUTSIDE_PHASE_PROTOCOL')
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
                transport=isinstance(exc,(openai.APIConnectionError,openai.APITimeoutError)) and status is None
                error={'exception':type(exc).__name__,'http_status':status,'message':str(exc).replace(self.key,'[REDACTED]'),
                       'usage':None,'amount_usd':None,'provider_outcome':'unknown' if transport else 'HTTP_error',
                       'wall_seconds':time.perf_counter()-start,'physical_attempt':len(attempts)+1}
                save(dest/(stem+'.error.json'),error);self.event(dict(base,event='failed',**error))
                if transport and len(attempts)<2:
                    time.sleep([5,15][len(attempts)]);continue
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
