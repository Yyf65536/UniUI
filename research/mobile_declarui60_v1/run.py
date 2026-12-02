"""Two bounded workers, no score-driven selection or visual feedback in DeclarUI."""
from .common import *
from .client import Client,WindowClosed
from . import prompts
from viewport_v3_live.client import StopRun
from viewport_v4.common import NODE
from mobile85_feedback_v17.engine import measure,available
from mobile_feedback_v17.render import Emitter
import subprocess,fcntl,traceback,time
from concurrent.futures import ThreadPoolExecutor

def ask(client,stage,body,bindings,field,path):
 if path.exists():return path.read_text()
 text,raw=client.call(stage,body,bindings)
 wire=path.parent/(path.stem+'.WIRE_OUTPUT.txt')
 if not wire.exists():wire.write_text(text)
 else:assert wire.read_text()==text,'REPLAY_OUTPUT_CHANGED'
 obj=json.loads(text);assert set(obj)=={field} and isinstance(obj[field],str) and obj[field].strip(),'SCHEMA_FAILURE'
 path.write_text(obj[field]);return obj[field]

def page_run(p,worker):
 dest=N/'pages'/p;dest.mkdir(parents=True,exist_ok=True)
 if (dest/'RESULT.json').exists():return read(dest/'RESULT.json')
 c=Client(dest/'api',MODEL,N/'PROTOCOL.json');entry=read(N/'SOURCES.json')[p]
 emitter=Emitter(dict(labels=[],controls=[],basis='no manual annotations'),N/'workers'/str(worker)/'expo',port=8971+worker)
 try:
  perception=read(N/'perception'/p/'RESULT.json');crops=perception['crops'];descriptions=[]
  for i in range(0,max(1,len(crops)),9):
   b,images=prompts.types(p,crops[i:i+9]);path=dest/f'components-{i//9+1:02d}.txt'
   descriptions.append(ask(c,f'p{p}-components-{i//9+1:02d}',b,images,'description',path))
  description='\n'.join(descriptions);(dest/'component_type.txt').write_text(description)
  (body,bindings),ptg=prompts.generation(p,description);save(dest/'PTG.json',ptg)
  history=[];last=None
  for attempt in range(4):
   folder=dest/('initial' if attempt==0 else f'compile-repair-{attempt}');folder.mkdir(parents=True,exist_ok=True)
   receipt=folder/'ATTEMPT.json'
   try:
    code=ask(c,f'p{p}-code-{attempt}',body,bindings,'tsx',folder/'GeneratedScreen.tsx')
   except (json.JSONDecodeError,AssertionError) as exc:
    if isinstance(exc,AssertionError) and str(exc)!='SCHEMA_FAILURE':raise
    code=(folder/'GeneratedScreen.WIRE_OUTPUT.txt').read_text()
    result=dict(status='schema_failed',errors='Structured transport parsing failed: '+str(exc),
      original_response_preserved=True,code_executed=False,content_truncated=False)
    if receipt.exists():assert read(receipt)==result
    else:save(receipt,result)
   else:
    if receipt.exists():result=read(receipt)
    else:
     result=measure(folder,entry,emitter);save(receipt,result)
   history.append(dict(attempt=attempt,folder=str(folder),status=result['status']));last=result
   if available(result):
    row=dict(page=p,model=MODEL,arm='declarui',status='success',render_folder=str(folder),
     first_generation_success=attempt==0,compiler_corrections=attempt,geometry_pass=result.get('geometry_pass'),
     code_admissible=result.get('code_admissible'),history=history,metrics=None)
    save(dest/'RESULT.json',row);print('page',p,'success','repair',attempt,flush=True);return row
   errors=result.get('errors')
   log=folder/'evaluation/render.log'
   if log.exists():errors=log.read_text()[-16000:]
   body,bindings=prompts.repair(p,code,json.dumps(errors,ensure_ascii=False))
  row=dict(page=p,model=MODEL,arm='declarui',status='failed',render_folder=None,metrics=None,
    first_generation_success=False,compiler_corrections=3,history=history,error=last)
  save(dest/'RESULT.json',row);print('page',p,'failed',flush=True);return row
 finally:c.close()

def worker_body(i):
 for p in PAGES[i::2]:
  while not (N/'perception'/p/'RESULT.json').exists():
   from .client import window
   window()
   if (N/'PERCEPTION_FAILED.json').exists():raise RuntimeError('PERCEPTION_FAILED')
   time.sleep(5)
  page_run(p,i)

def worker(i):
 try:return worker_body(i)
 except BaseException as exc:
  save(N/'DISPATCH_STOP.json',dict(error=type(exc).__name__,detail=str(exc),worker=i))
  raise

def main():
 lock=(N/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 save(N/'ACTIVE_HANDOFF.json',dict(status='running',pid=os.getpid(),pages=PAGES,original_results_read_only=True))
 try:
  with ThreadPoolExecutor(max_workers=2) as pool:
   fs=[pool.submit(worker,i) for i in range(2)]
   for f in fs:f.result()
 except BaseException as e:
  save(N/'DISPATCH_STOP.json',dict(error=type(e).__name__,detail=str(e)))
  save(N/'ACTIVE_HANDOFF.json',dict(status='stopped',error=type(e).__name__,detail=str(e),trace=traceback.format_exc(),original_results_read_only=True))
  raise
 save(N/'GENERATION_COMPLETE.json',dict(pages=PAGES,rows=[read(N/'pages'/p/'RESULT.json') for p in PAGES]))
 save(N/'ACTIVE_HANDOFF.json',dict(status='generation_complete_pending_metrics',pages=PAGES,original_results_read_only=True))
if __name__=='__main__':main()
