"""Bounded two-worker generation. No visual feedback or metric-selected output."""
from .common import *
from .client import Client,WindowClosed
from . import prompts
from .runtime import analyze
from mobile_flutter20_v1.direct import validate_dart
from mobile_flutter20_v1.candidates import SCORABLE_NONCONFORMANCE
from concurrent.futures import ThreadPoolExecutor
import fcntl,traceback,argparse

def ask(client,stage,body,bindings,field,path):
 if path.exists():
  preserved=json.loads((path.parent/(path.stem+'.WIRE_OUTPUT.txt')).read_text())
  assert set(preserved)=={field} and preserved[field]==path.read_text(),'CACHED_OUTPUT_DRIFT'
  return path.read_text()
 text,raw=client.call(stage,body,bindings)
 wire=path.parent/(path.stem+'.WIRE_OUTPUT.txt')
 if wire.exists():assert wire.read_text()==text,'REPLAY_OUTPUT_CHANGED'
 else:wire.write_text(text)
 value=json.loads(text)
 if not (isinstance(value,dict) and set(value)=={field} and isinstance(value[field],str) and value[field].strip()):
  raise ValueError('SCHEMA_FAILURE')
 path.write_text(value[field]);return value[field]

def page_run(page):
 dest=N/'pages'/page;dest.mkdir(parents=True,exist_ok=True)
 if (dest/'GENERATION.json').exists():return read(dest/'GENERATION.json')
 c=Client(dest/'api',MODEL,N/'PROTOCOL.json')
 try:
  crops=read(PRIOR/'perception'/page/'RESULT.json')['crops'];descriptions=[]
  for i in range(0,max(1,len(crops)),9):
   body,bindings=prompts.types(page,crops[i:i+9])
   descriptions.append(ask(c,f'p{page}-components-{i//9+1:02d}',body,bindings,'description',dest/f'components-{i//9+1:02d}.txt'))
  description='\n'.join(descriptions);(dest/'component_type.txt').write_text(description)
  (body,bindings),ptg=prompts.generation(page,description);save(dest/'PTG.json',ptg)
  history=[];first_analysis=None;first_contract=None;chosen=None
  for attempt in range(4):
   folder=dest/('initial' if attempt==0 else f'compile-repair-{attempt}');folder.mkdir(parents=True,exist_ok=True)
   receipt=folder/'ATTEMPT.json';codepath=folder/'GeneratedScreen.dart'
   try:code=ask(c,f'p{page}-code-{attempt}',body,bindings,'dart',codepath)
   except (json.JSONDecodeError,ValueError) as error:
    if not isinstance(error,json.JSONDecodeError) and str(error)!='SCHEMA_FAILURE':raise
    code=(folder/'GeneratedScreen.WIRE_OUTPUT.txt').read_text()
    result=dict(status='schema_failed',errors=str(error),code_executed=False,validation=None,analysis=None)
   else:
    if receipt.exists():result=read(receipt)
    else:
     validation=validate_dart(code);blocking=set(validation['issues'])-SCORABLE_NONCONFORMANCE
     analysis=None if blocking else analyze(codepath,folder)
     status='available' if analysis and analysis['passed'] else 'execution_review_failed' if blocking else 'dart_analysis_failed'
     errors=sorted(blocking) if blocking else (analysis['errors'] or ['ANALYZER_RETURN_CODE:'+str(analysis['returncode'])]) if not analysis['passed'] else []
     result=dict(status=status,errors=errors,validation=validation,analysis=analysis,source_sha256=sha(codepath))
   if receipt.exists():assert read(receipt)==result
   else:save(receipt,result)
   if attempt==0:
    first_analysis=(result['analysis']['passed'] if result.get('analysis') else None)
    first_contract=(result['validation']['passed'] if result.get('validation') else False)
   history.append(dict(attempt=attempt,folder=str(folder),status=result['status']))
   if result['status']=='available':chosen=codepath;break
   body,bindings=prompts.repair(page,code,json.dumps(result['errors'],ensure_ascii=False))
  row=dict(page=page,arm='declarui',model=MODEL,backend='FlutterAndroid',chosen=str(chosen) if chosen else None,
   source_sha256=sha(chosen) if chosen else None,analysis_pass=chosen is not None,
   first_dart_analysis_success=first_analysis,initial_generation_success=first_contract,
   first_code_available=history[0]['status']=='available',compiler_corrections=len(history)-1,history=history,
   constraint_pass=result['validation']['passed'] if result.get('validation') else False,
   constraint_issues=result['validation']['issues'] if result.get('validation') else ['SCHEMA_FAILURE'])
  save(dest/'GENERATION.json',row)
  if not chosen:save(dest/'RESULT.json',dict(row,status='failed',failure_stage='code_generation_or_analysis',build_success=False,render_success=False,render_folder=None,geometry_pass=None,metrics=None))
  print('page',page,'available',bool(chosen),'corrections',len(history)-1,flush=True);return row
 finally:c.close()

def worker(index,pages):
 try:
  for page in pages[index::2]:page_run(page)
 except BaseException as error:
  # Stop reservations immediately, even if the other future is awaited first.
  if not (N/'DISPATCH_STOP.json').exists():
   save(N/'DISPATCH_STOP.json',dict(reason=type(error).__name__,detail=str(error)))
  raise
def main(pages):
 lock=(N/'run.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 save(N/'ACTIVE_HANDOFF.json',dict(status='generating',pid=os.getpid(),pages=pages,original_results_read_only=True))
 try:
  with ThreadPoolExecutor(max_workers=2) as pool:
   futures=[pool.submit(worker,i,pages) for i in range(2)]
   for f in futures:f.result()
 except BaseException as error:
  save(N/'DISPATCH_STOP.json',dict(reason=type(error).__name__,detail=str(error)))
  save(N/'ACTIVE_HANDOFF.json',dict(status='stopped',error=type(error).__name__,detail=str(error),traceback=traceback.format_exc()))
  raise
 all_done=all((N/'pages'/p/'GENERATION.json').exists() for p in PAGES)
 if all_done:save(N/'GENERATION_COMPLETE.json',dict(pages=PAGES,rows=[read(N/'pages'/p/'GENERATION.json') for p in PAGES]))
 save(N/'ACTIVE_HANDOFF.json',dict(status='generation_complete_pending_native_render' if all_done else 'subset_complete',pages=pages,original_results_read_only=True))
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--pages',nargs='+',default=PAGES);args=parser.parse_args()
 assert len(args.pages)==len(set(args.pages)) and set(args.pages)<=set(PAGES)
 main(args.pages)
