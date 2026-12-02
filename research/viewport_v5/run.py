"""One fixed six-page layout probe per legacy model, max40 physical each."""
import fcntl,os,traceback
from pathlib import Path
from viewport_v4.common import ROOT,OUT as V4,read,save,sha,verify
from viewport_v4 import live
from viewport_v4.strict_wire import local_schema,lower_local
from viewport_v3_live.client import TerminalBatch,StopRun
from .prepare import N,PAGES
from .client import Client
MODELS=['glm-5.3-flash','deepseek-v4.1-flash']
ORIGINAL_REQUEST=live.request

def request(stage,entry,chunk,images,shallow=None,background=None,repair=None):
 body,bindings=ORIGINAL_REQUEST(stage,entry,chunk,images,shallow,background,repair)
 body['model']=CURRENT_MODEL
 if stage=='local':body['text']['format']['schema']=local_schema(chunk)
 body['input'][0]['content'].append({'type':'input_text','text':'''LAYOUT-FIRST TARGET (user update 2026-11-05): exact artwork, icon identity and photo texture are not evaluated. Preserve each visual asset's source bounding footprint and adjacent layout using a plain supported placeholder where needed. Use a separator with explicit width,height,backgroundColor for an artwork rectangle, or an allowed neutral icon. Never remove a control because its exact glyph is unsupported. Keep buttons, input boxes, text, tab positions and source spatial hierarchy. Preserve the share button as a real button at top-right on the article page. All icons MUST supply explicit fontSize,lineHeight,color and extras in the icon-specific style object; width/height are container sizes and do not size glyphs. Other node styles remain sparse arrays. Do not invent icons or styles beyond the schema. Missing artwork detail is acceptable; missing functional component footprint or changed text layout is not. Every actual glyph and node still must fit its fixed ownership region without clipping.'''} )
 return body,bindings

def init():
 assert read(N/'OPENAI_LAYOUT_READINESS.json')['layout_probe_allowed']
 paths=[*Path(__file__).parent.glob('*.py'),*Path(ROOT/'research/viewport_v4').glob('*.py'),ROOT/'src/uniui/llm.py',ROOT/'scripts/local_pilot.py',N/'SOURCES.json',N/'SCOPE.json']
 save(N/'IMPLEMENTATION_FREEZE.json',{str(p):sha(p) for p in paths})
 for model in MODELS:
  f=N/model;f.mkdir(exist_ok=False);save(f/'PROGRESS.json',{'status':'prepared','pid':None,'pages':{}})

def check():
 verify()
 for p,d in read(N/'PRESERVED_V4.json').items():assert sha(p)==d,p
 for p,d in read(N/'IMPLEMENTATION_FREEZE.json').items():assert sha(p)==d,p

def run():
 global CURRENT_MODEL
 with (N/'process.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);check();sources=read(N/'SOURCES.json')
  save(N/'ACTIVE_HANDOFF.json',{'status':'running','pid':os.getpid(),'pages':PAGES,'models':MODELS,'cap_per_model':40})
  live.lower_local=lower_local;live.request=request
  try:
   for model in MODELS:
    CURRENT_MODEL=model;folder=N/model;live.LIVE=folder;progress=read(folder/'PROGRESS.json');assert progress['status']=='prepared'
    client=Client(folder,model,40);progress.update(status='running',pid=os.getpid());save(folder/'PROGRESS.json',progress)
    try:
     for page in PAGES:
      progress['current_page']=page;save(folder/'PROGRESS.json',progress)
      try:row=live.synthesize(client,page,sources[page])
      except TerminalBatch as exc:row={'page':page,'status':'generation_failed','error':str(exc)}
      progress['pages'][page]=row;save(folder/f'page-{page}/RESULT.json',row);save(folder/'PROGRESS.json',progress)
      print(model,page,row['status'],flush=True)
     progress['status']='completed'
    except Exception as exc:
     progress.update(status='stopped',error=type(exc).__name__+':'+str(exc));raise
    finally:
     client.close();progress['pid']=None;save(folder/'PROGRESS.json',progress)
   check();save(N/'ACTIVE_HANDOFF.json',{'status':'completed_pending_audit','pid':None})
  except Exception as exc:
   save(N/'LOCAL_STOP.json',{'error':type(exc).__name__+':'+str(exc),'traceback':traceback.format_exc()})
   save(N/'ACTIVE_HANDOFF.json',{'status':'stopped','pid':None,'error':type(exc).__name__+':'+str(exc)})
   raise
if __name__=='__main__':
 import sys
 {'init':init,'run':run}[sys.argv[1]]()
