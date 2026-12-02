"""Two-worker source-only Direct / author DeclarUI Flutter, fixed60."""
from .common import *
from .client import Client
from . import prompts
from .runtime import analyze
from mobile_declarui_flutter20_v1.run import ask
from mobile_flutter20_v1.direct import code_body,validate_dart
from mobile_flutter20_v1.candidates import SCORABLE_NONCONFORMANCE
from concurrent.futures import ThreadPoolExecutor
import fcntl,traceback

def page(p,arm):
 dest=N/'pages'/p/arm;dest.mkdir(parents=True,exist_ok=True)
 if (dest/'GENERATION.json').exists():return
 c=Client(dest/'api',MODEL,N/'PROTOCOL.json')
 try:
  if arm=='declarui':
   crops=read(N/'perception'/p/'RESULT.json')['crops'];descriptions=[]
   for i in range(0,max(1,len(crops)),9):
    body,bindings=prompts.types(p,crops[i:i+9])
    descriptions.append(ask(c,f'p{p}-declarui-components-{i//9+1:02d}',body,bindings,'description',dest/f'components-{i//9+1:02d}.txt'))
   (body,bindings),ptg=prompts.generation(p,'\n'.join(descriptions));save(dest/'PTG.json',ptg)
  else:body,bindings=code_body(read(SOURCES)[p])
  history=[];chosen=None
  for attempt in range(4 if arm=='declarui' else 2):
   folder=dest/('initial' if attempt==0 else f'compile-repair-{attempt}');folder.mkdir(exist_ok=True);source=folder/'GeneratedScreen.dart'
   try:code=ask(c,f'p{p}-{arm}-code-{attempt}',body,bindings,'dart',source)
   except (json.JSONDecodeError,ValueError) as exc:
    if not isinstance(exc,json.JSONDecodeError) and str(exc)!='SCHEMA_FAILURE':raise
    code=(folder/'GeneratedScreen.WIRE_OUTPUT.txt').read_text()
    result=dict(status='schema_failed',errors=str(exc),validation=None,analysis=None)
   else:
    validation=validate_dart(code);blocking=set(validation['issues'])-SCORABLE_NONCONFORMANCE
    analysis=None if blocking else analyze(source,folder)
    status='available' if analysis and analysis['passed'] else 'execution_review_failed' if blocking else 'dart_analysis_failed'
    errors=sorted(blocking) if blocking else (analysis['errors'] or ['ANALYZER_RETURN_CODE:'+str(analysis['returncode'])]) if not analysis['passed'] else []
    result=dict(status=status,errors=errors,validation=validation,analysis=analysis,source_sha256=sha(source))
   save(folder/'ATTEMPT.json',result);history.append(dict(attempt=attempt,status=result['status'],folder=str(folder)))
   if result['status']=='available':chosen=source;break
   if arm=='declarui':body,bindings=prompts.repair(p,code,json.dumps(result['errors']))
   else:body,bindings=code_body(read(SOURCES)[p],result['errors'],code)
  first=read(dest/'initial/ATTEMPT.json')
  receipt=dict(page=p,arm=arm,model=MODEL,backend='FlutterAndroid',chosen=str(chosen) if chosen else None,first_code_available=history[0]['status']=='available',
   first_dart_analysis_success=first['analysis']['passed'] if first.get('analysis') else None,compiler_corrections=len(history)-1,history=history,
   constraint_pass=result['validation']['passed'] if result.get('validation') else False,constraint_issues=result['validation']['issues'] if result.get('validation') else ['SCHEMA_FAILURE'])
  save(dest/'GENERATION.json',receipt)
  if not chosen:save(dest/'RESULT.json',dict(receipt,status='failed',failure_stage='code_generation_or_analysis',render_folder=None,metrics=None))
  print(arm,p,'available',bool(chosen),'repairs',len(history)-1,flush=True)
 finally:c.close()

def main():
 import queue,time
 with (N/'baselines.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  tasks=queue.Queue()
  for p in PAGES:
   for a in ('direct','declarui'):tasks.put((p,a))
  def worker(i):
   try:
    if i==1:
     # The second baseline slot opens only after the native-feedback worker
     # has closed every page and therefore all its physical requests.
     while not (N/'FEEDBACK_COMPLETE.json').exists():
      if (N/'DISPATCH_STOP.json').exists() or tasks.empty():return
      time.sleep(1)
    while True:
     if (N/'DISPATCH_STOP.json').exists():return
     try:p,a=tasks.get_nowait()
     except queue.Empty:return
     page(p,a);tasks.task_done()
   except BaseException as exc:
    save(N/'DISPATCH_STOP.json',dict(error=type(exc).__name__,detail=str(exc),traceback=traceback.format_exc(),updated=now()));raise
  with ThreadPoolExecutor(max_workers=2) as pool:
   futures=[pool.submit(worker,i) for i in range(2)]
   for f in futures:f.result()
  assert tasks.empty() and not (N/'DISPATCH_STOP.json').exists(),'BASELINES_INCOMPLETE'
  save(N/'BASELINES_GENERATED.json',dict(pages=PAGES,created=now()))
if __name__=='__main__':main()
