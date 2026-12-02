"""New cohort only: original GUIGroup through the verified official transport."""
import base64,fcntl,json,math,os,shutil,sys,traceback
from pathlib import Path
from .common import ROOT,N,GUI,MODEL,read,save,sha,now
from mobile_feedback_v2_format.window import require_dispatch,END
from html484_deepseek_official_v3.client import Client as Official,ENDPOINT,WIRE_MODEL,RESPONSE_MODEL
from html_generation_v5.length_policy_v2 import LADDERS
from viewport_v3_live.client import StopRun,TerminalBatch

class Client(Official):
    def check(self,stage,body):
        if (self.run_root/'DISPATCH_STOP.json').exists():raise StopRun('PEER_STOP_DRAIN_ONLY')
        require_dispatch();return super().check(stage,body)
    def event(self,value):
        if value.get('event')=='started':require_dispatch(value['wire_max_tokens'])
        result=super().event(value)
        if value.get('outcome')=='policy_refusal':
            save(self.run_root/'PROVIDER_STOP.json',dict(outcome='policy_refusal',stage=value.get('stage')))
        return result

class Adapter:
    def __init__(self,client,page):self.client,self.page,self.stage,self.index=client,page,'unset',0
    def chat_generate_claude_png(self,path,prompt):
        self.index+=1
        logical={e['logical_call'] for e in self.client.events() if e['event']=='started'}
        stage=f'p{self.page}-source-{self.stage}-{self.index}'
        if stage not in logical and len(logical)>=40:raise StopRun('SOURCE_PAGE_LOGICAL_CAP40')
        path=Path(path)
        blocks=[dict(type='input_text',text=prompt+'\nJSON transport envelope only: return {"result": <the exact array or object requested above>}. No markdown. Preserve the requested content and coordinates.'),dict(type='input_image',detail='high',image_url='data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode())]
        body=dict(model=MODEL,input=[dict(role='user',content=blocks)],reasoning={'effort':'low'},max_output_tokens=16384,store=False,text={'format':dict(type='json_schema',name='upstream_envelope',strict=True,schema={'type':'object','properties':{'result':{}},'required':['result'],'additionalProperties':False})})
        text,raw=self.client.call(stage,body,[dict(path=str(path),sha256=sha(path))])
        value=json.loads(text)
        assert isinstance(value,dict) and set(value)=={'result'},'UPSTREAM_ENVELOPE_SCHEMA'
        return json.dumps(value['result'],ensure_ascii=False), (raw.get('usage') or {}).get('total_tokens',0)
    chat_generate_claude_jpg=chat_generate_claude_png

def prepare():
    dest=N/'SOURCE_PROTOCOL.json'
    if dest.exists():return
    cohort=read(N/'COHORT.json');assert cohort['pages']==[str(i) for i in range(1,21)]
    official=N/'OFFICIAL_PROTOCOL.json'
    save(official,dict(endpoint=ENDPOINT,wire_model=WIRE_MODEL,expected_response_model=RESPONSE_MODEL,credential_loader='html484_deepseek_official_v3.client.credentials; no secret copied'))
    files=[N/'COHORT.json',official,Path(__file__),Path(__file__).with_name('common.py')]
    for r in cohort['receipts']:
        for k in ('source','native_content','reference'):
            assert sha(r[k])==r[k+'_sha256'];files.append(Path(r[k]))
        files.extend([N/'detection'/kind/(r['page']+'.json') for kind in ('ocr','uied')])
    for folder in ('html484_deepseek_official_v3','html484_deepseek_v1','html50_deepseek_v1','html_generation_v5'):
        files.extend((ROOT/'research'/folder).glob('*.py'))
    files.extend(GUI.glob('*.py'));files.extend((GUI/'util').rglob('*.py'))
    save(dest,dict(run_root=str(N),models=[MODEL],pages=cohort['pages'],length_ladders=LADDERS,official_protocol=str(official),input_bindings={str(f):sha(f) for f in files},logical_cap=300,physical_cap=450,per_page_logical_cap=40,scope='source grouping only, first20; downstream protocol separately frozen before generation',method='Original GUIGroup methods/prompts; per-page local alias1 avoids original ID<=10 guard; JSON envelope only; no content deletion or score input',sdk_retries=0,created=now()))

def run(index=0):
    assert (N/'SOURCE_PROTOCOL.json').exists();sys.path.insert(0,str(GUI));os.chdir(GUI)
    from orgalayout import OrgaLayout
    with (N/('source-process-'+str(index)+'.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        rows=[];save(N/('SOURCE_PROGRESS-'+str(index)+'.json'),dict(status='running',pid=os.getpid(),updated=now()))
        for receipt in read(N/'COHORT.json')['receipts'][index::3]:
            p=receipt['page'];folder=N/'grouping'/p;result=folder/'RESULT.json'
            if result.exists():rows.append(read(result));continue
            for name in ('inputs','uied','color','area','group','nogroup','review','final','dec'): (folder/name).mkdir(parents=True,exist_ok=True)
            for src,dst in [(Path(receipt['native_content']),folder/'inputs/1.png'),(N/'detection/uied'/f'{p}.json',folder/'uied/1.json')]:
                if dst.exists():assert sha(dst)==sha(src)
                else:shutil.copy2(src,dst)
            client=Client(folder/'client',MODEL,N/'SOURCE_PROTOCOL.json');adapter=Adapter(client,p);pipe=OrgaLayout(api_client=adapter)
            d=lambda name:str(folder/name)
            stages=[('annotate',pipe.annotator.get_color_image,('inputs','color','uied')),('semantics',pipe.get_functional_area,('inputs','area')),('position',pipe.grouping,('color','group','area','dec','uied')),('draw_initial',pipe.draw_grouping,('inputs','group','group')),('expand',pipe.expand_boundaries,('inputs','group','group')),('find_unmatched',pipe.draw_nogroup,('inputs','group','uied','nogroup')),('describe_unmatched',pipe.review_element_description,('inputs','nogroup','nogroup','color')),('review',pipe.area_review,('inputs','nogroup','review','group','nogroup','uied')),('merge',pipe.simple_merge_and_draw,('inputs','nogroup','review','group','final'))]
            try:
                for name,fn,args in stages:
                    done=folder/(name+'.done.json')
                    if done.exists():continue
                    adapter.stage=name;adapter.index=0
                    save(N/('SOURCE_PROGRESS-'+str(index)+'.json'),dict(status='running',pid=os.getpid(),page=p,stage=name,closed_pages=len(rows),updated=now()))
                    print('source',p,name,flush=True);fn(*map(d,args))
                    if name=='expand':read(folder/'group/1_function.json')
                    save(done,dict(completed=now()))
                final=folder/'final/1.json';fallback=not final.exists()
                if fallback:shutil.copy2(folder/'group/1_function.json',final)
                groups=read(final);w,h=receipt['native_content_size'];assert groups
                for g in groups:
                    a,b,c,e=[g['boundingBox'][k] for k in ('x1','y1','x2','y2')]
                    assert all(type(v) in (int,float) and math.isfinite(v) for v in (a,b,c,e)) and 0<=a<c<=w and 0<=b<e<=h,'SOURCE_GROUP_BOUNDS'
                row=dict(page=p,status='success',final_json=str(final),sha256=sha(final),group_count=len(groups),used_expanded_fallback=fallback,source_sha256=receipt['native_content_sha256'])
                save(result,row);rows.append(row)
            except (StopRun,TerminalBatch):
                save(N/('SOURCE_PROGRESS-'+str(index)+'.json'),dict(status='stopped',page=p,stage=adapter.stage,pid=None,traceback=traceback.format_exc(),updated=now()));raise
            except Exception as exc:
                row=dict(page=p,status='failed',failure_stage=adapter.stage,error=type(exc).__name__+':'+str(exc),traceback=traceback.format_exc());save(result,row);rows.append(row)
            finally:client.close()
            save(N/('SOURCE_RESULTS-'+str(index)+'.json'),rows)
        save(N/('SOURCE_PROGRESS-'+str(index)+'.json'),dict(status='complete',pid=None,closed_pages=len(rows),updated=now()))

