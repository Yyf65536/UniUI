"""Official-only multi-image adapter; independent request journal and hard cap."""
import base64
import json
import re
import time
import uuid
from pathlib import Path
import sys
from PIL import Image

GUI=Path('$STUDY_ROOT/code/GUIGroup')
sys.path.insert(0,str(GUI))
from openai_official import OfficialOpenAIClient, BASE_URL, save_json, sha


class PilotClient(OfficialOpenAIClient):
    def __init__(self,model,output_dir,run_root,max_calls=16):
        super().__init__(model,output_dir,run_root,max_calls=16)

    def generate(self,image_path,prompt):
        return self.generate_many([('source',Path(image_path))],prompt)

    def generate_many(self,images,prompt):
        stop=self.run_root/'STOP.json'
        if stop.exists():raise RuntimeError('RUN_STOPPED')
        journal=self.run_root/'requests.jsonl'
        events=[json.loads(l) for l in journal.read_text().splitlines()] if journal.exists() else []
        calls=sum(e['event']=='started' for e in events)
        if calls>=self.max_calls:raise RuntimeError('HARD_REQUEST_CAP')
        ident=str(uuid.uuid4());stem=f'{calls+1:03d}-{self.stage}-{ident[:8]}'
        prompt='FIXED SOURCE VIEWPORT: a resolution-based crop was applied before generation and can truncate application content. Reconstruct only the visible viewport. Do not invent content outside it. Do not synthesize OS status/navigation glyphs. Preserve all visible app-owned headers, buttons and tabs.\n'+prompt
        content=[{'type':'input_text','text':prompt}];bindings=[]
        for label,path in images:
            with Image.open(path) as im:mime=Image.MIME[im.format];size=list(im.size)
            bindings.append({'label':label,'path':str(path),'sha256':sha(path),'size':size})
            content += [{'type':'input_text','text':label},{'type':'input_image','image_url':f'data:{mime};base64,'+base64.b64encode(path.read_bytes()).decode(),'detail':'high'}]
        body={'model':self.model,'instructions':'You are a UI researcher producing validated semantic layouts.',
              'input':[{'role':'user','content':content}],'reasoning':{'effort':'low'},'max_output_tokens':16384,'store':False}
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
