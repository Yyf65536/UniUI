"""Explicitly separate official credentials from legacy provider credentials."""
import sys,json,time,uuid,base64,re
from pathlib import Path
from PIL import Image
from viewport_v2.client import PilotClient as OfficialMethods
from openai_official import load_key,BASE_URL,save_json,sha
from uniui.llm import OpenAIChatClient
ROOT=Path(__file__).resolve().parents[2]
class PilotClient(OfficialMethods):
 def __init__(self,model,output_dir,run_root,max_calls=320):
  self.model=model;self.output_dir=Path(output_dir);self.output_dir.mkdir(parents=True,exist_ok=True);self.run_root=Path(run_root);self.max_calls=320;self.stage='unset'
  import httpx2 as httpx
  from openai import OpenAI
  if model in ('gpt-6.1-sol','gpt-5.6-terra'):
   self.key=load_key();self.client=OpenAI(api_key=self.key,base_url=BASE_URL,max_retries=0,http_client=httpx.Client(trust_env=False,follow_redirects=False,timeout=httpx.Timeout(300,connect=30)))
  elif model in ('glm-5.3-flash','deepseek-v4.1-flash'):
   from local_pilot import credentials_from_legacy
   cfg=credentials_from_legacy(ROOT.parent/'expo_pipeline.py');assert cfg['api_key']!=load_key()
   self.key=cfg['api_key'];self.raw=OpenAIChatClient(model,**cfg);self.client=self.raw.client
   self.raw.stream=True;self.raw.reasoning_effort='low';self.raw.max_output_tokens=16384;self.raw.request_timeout=180;self.raw.stream_deadline=600
  else:raise ValueError('UNAUTHORIZED_MODEL')
 def generate_many(self,images,prompt):
  if self.model.startswith('gpt-'):return self.official_many(images,prompt)
  if (self.run_root/'STOP.json').exists():raise RuntimeError('RUN_STOPPED')
  journal=self.run_root/'requests.jsonl';events=[json.loads(l) for l in journal.read_text().splitlines()] if journal.exists() else []
  if sum(x['event']=='started' for x in events)>=320:raise RuntimeError('CAP')
  ident=str(uuid.uuid4());stem=f'{self.model}-{self.stage}-{ident[:8]}';req=self.output_dir/(stem+'.request.json')
  content=[{'text':'FIXED SOURCE VIEWPORT. Reproduce only visible application content; do not invent system bars. '+prompt}]
  for label,p in images:content.extend([{'text':label},{'image':'data:image/png;base64,'+base64.b64encode(Path(p).read_bytes()).decode()}])
  save_json(req,{'model':self.model,'endpoint':'https://gateway.example.invalid/v1/chat/completions','prompt':prompt,'images':[{'path':str(p),'sha256':sha(p)} for _,p in images],'stream':True,'reasoning_effort':'low','max_output_tokens':16384,'sdk_retries':0})
  base={'request_id':ident,'model':self.model,'stage':self.stage,'request_file':str(req)};self.event(dict(base,event='started'));start=time.perf_counter()
  try:text=self.raw.complete([{'role':'user','content':content}])
  except Exception as exc:
   error={'exception':type(exc).__name__,'http_status':getattr(exc,'status_code',None),'message':str(exc).replace(self.key,'[REDACTED]'),'usage':self.raw.last_usage,'provider_outcome':'unknown','transport':self.raw.last_transport}
   save_json(self.output_dir/(stem+'.error.json'),error);self.event(dict(base,event='failed',wall_seconds=time.perf_counter()-start,**error));save_json(self.run_root/'STOP.json',error);raise RuntimeError('PROVIDER_STOP') from None
  save_json(self.output_dir/(stem+'.response.json'),{'text':text,'usage':self.raw.last_usage,'response_model':self.raw.last_response_model,'transport':self.raw.last_transport})
  self.event(dict(base,event='completed',wall_seconds=time.perf_counter()-start,usage=self.raw.last_usage,response_model=self.raw.last_response_model))
  match=re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```',text.strip());return (match.group(1) if match else text.strip()),(self.raw.last_usage or {}).get('total_tokens',0)

 def official_many(self,images,prompt):
     stop=self.run_root/'STOP.json'
     if stop.exists():raise RuntimeError('RUN_STOPPED')
     journal=self.run_root/'requests.jsonl'
     events=[json.loads(l) for l in journal.read_text().splitlines()] if journal.exists() else []
     calls=sum(e['event']=='started' for e in events)
     if self.model=='gpt-6.1-sol' and calls>=80:raise RuntimeError('GROUP_REQUEST_CAP')
     if calls>=self.max_calls:raise RuntimeError('HARD_REQUEST_CAP')
     ident=str(uuid.uuid4());stem=f'{calls+1:03d}-{self.stage}-{ident[:8]}'
     prompt='FIXED SOURCE VIEWPORT: a resolution-based crop was applied before generation and can truncate application content. Reconstruct only the visible viewport. Do not invent content outside it. Do not synthesize OS status/navigation glyphs. Preserve all visible app-owned headers, buttons and tabs.\n'+prompt
     content=[{'type':'input_text','text':prompt}];bindings=[]
     for label,path in images:
         with Image.open(path) as im:mime=Image.MIME[im.format];size=list(im.size)
         bindings.append({'label':label,'path':str(path),'sha256':sha(path),'size':size})
         content += [{'type':'input_text','text':label},{'type':'input_image','image_url':f'data:{mime};base64,'+base64.b64encode(path.read_bytes()).decode(),'detail':'high'}]
     body={'model':self.model,'instructions':'You are a UI researcher producing validated semantic layouts.',
           'input':[{'role':'user','content':content}],'reasoning':{'effort':('high' if self.model=='gpt-6.1-sol' else 'low')},'max_output_tokens':16384,'store':False}
     request=self.output_dir/f'{stem}.request.json'
     save_json(request,{'model':self.model,'endpoint':BASE_URL+'/responses','prompt':prompt,'images':bindings,
                        'reasoning':body['reasoning'],'max_output_tokens':16384,'sdk_retries':0,'store':False})
     base={'request_id':ident,'model':self.model,'stage':self.stage,'request_file':str(request)}
     self.event(dict(base,event='started'));start=time.perf_counter()
     try:response=self.client.responses.create(**body)
     except Exception as exc:
         error={'exception':type(exc).__name__,'http_status':getattr(exc,'status_code',None),
                'message':str(exc).replace(self.key,'[REDACTED]'),'usage':None,'amount_usd':None,'provider_outcome':'unknown'}
         save_json(self.output_dir/f'{stem}.error.json',error)
         self.event(dict(base,event='failed',wall_seconds=time.perf_counter()-start,**error));save_json(stop,error)
         raise RuntimeError('OFFICIAL_REQUEST_FAILED_AND_STOPPED') from None
     raw=response.model_dump(mode='json');output=self.output_dir/f'{stem}.response.json';save_json(output,raw)
     self.event(dict(base,event='completed',wall_seconds=time.perf_counter()-start,response_file=str(output),
                     usage=raw.get('usage'),response_model=response.model,response_status=response.status,
                     provider_request_id=getattr(response,'_request_id',None),amount_usd=None))
     refusals=[c for x in raw.get('output',[]) for c in x.get('content',[]) if c.get('type')=='refusal']
     if refusals or response.status!='completed' or not response.output_text.strip():
         save_json(stop,dict(base,reason='refusal_or_incomplete',refusals=refusals,status=response.status))
         raise RuntimeError('PROVIDER_STOP')
     text=response.output_text.strip();match=re.fullmatch(r'```(?:json)?\s*([\s\S]*?)\s*```',text)
     if match:text=match.group(1)
     return text,(raw.get('usage') or {}).get('total_tokens',0)
