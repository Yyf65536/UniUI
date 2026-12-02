"""Versioned repair for structural output failures, first two fixed pages only.

Keep prior failures; reuse bound accepted shallow plans; all physical requests
including phase1 count toward the same40/model cap. No geometry-only failure
is regenerated under this producer-format repair.
"""
import fcntl,os,shutil,traceback,time
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,render as original_render
from viewport_v4 import live
from viewport_v3_live.client import TerminalBatch
from . import run as first
from .prepare import N
from . import map_wire
from .client_json import Client as JSONClient

class Client(JSONClient):
 def events(self):
  # Keep all physical attempts in cap/closure accounting, but do not mistake
  # old wire responses for responses to the new map-wire request.
  events=super().events()
  for e in events:
   if not e['stage'].startswith('map1-'):e['stage']='history:'+e['stage']
  return events
 def call(self,stage,body,images):return super().call('map1-'+stage,body,images)

def request(stage,entry,chunk,images,shallow=None,background=None,repair=None):
 body,bindings=first.request(stage,entry,chunk,images,shallow,background,repair)
 if stage=='local':body['text']['format']['schema']=map_wire.local_schema(chunk)
 for item in body['input']:
  for c in item['content']:
   if c['type']=='input_text':
    c['text']=c['text'].replace('Styles use a sparse array of {key,value} pairs, no duplicate keys.','All styles use a single typed JSON object, for example {"fontSize":14,"lineHeight":18,"color":"#111111"}. Never use key/value arrays or numeric strings.')
    c['text']=c['text'].replace('All icons MUST supply explicit fontSize,lineHeight,color and extras in the icon-specific style object; width/height are container sizes and do not size glyphs. Other node styles remain sparse arrays.','Every node uses the SAME ordinary style object. Icon styles MUST explicitly contain fontSize,lineHeight,color; there is no extras field. width/height size containers, not glyphs.')
 return body,bindings

def serial_render(folder,unified):
 # Phase1 owns the shared Expo runner until its controller has exited.
 announced=False
 while read(N/'ACTIVE_HANDOFF.json').get('status')=='running':
  if not announced:print('generation saved; waiting for phase1 renderer owner to finish',flush=True);announced=True
  time.sleep(5)
 return original_render(folder,unified)

def run(model):
 src=N/model;p=read(src/'PROGRESS.json');assert p['status']=='completed'
 pages=[x for x in ['373','21'] if p['pages'][x]['status']=='generation_failed' and p['pages'][x].get('error','').startswith('STRUCTURAL_CORRECTION_EXHAUSTED')]
 dest=N/'map-json-repair-2'/model;dest.mkdir(parents=True,exist_ok=False)
 (dest/'requests.jsonl').write_bytes((src/'requests.jsonl').read_bytes())
 inputs={str(f):sha(f) for f in src.rglob('*') if f.is_file()}
 save(dest/'PROTOCOL.json',{'model':model,'fixed_candidate_pages':['373','21'],'eligible_pages':pages,'eligibility':'only structural failure, no reroll of geometry failures',
  'old_artifacts_readonly':inputs,'ledger_prefix_sha256':sha(src/'requests.jsonl'),'ledger_prefix_bytes':(src/'requests.jsonl').stat().st_size,
  'max_physical_requests_including_phase1':40,'max_corrections_per_batch_this_version':1,'wire_change':'uniform closed typed style maps, native JSON syntax mode; canonical node/style/layout constraints unchanged',
  'implementation_bindings':{str(f):sha(f) for f in Path(__file__).parent.glob('*.py')}})
 with (dest/'process.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  first.CURRENT_MODEL=model;live.LIVE=dest;live.request=request;live.lower_local=map_wire.lower_local;live.render=serial_render
  progress={'status':'running','pid':os.getpid(),'pages':{}};save(dest/'PROGRESS.json',progress)
  client=Client(dest,model,40);sources=read(N/'SOURCES.json')
  try:
   for page in pages:
    # Shallow contract and source bindings are unchanged; no paid re-generation.
    for old in (src/f'page-{page}').glob('shallow-*/ACCEPTED.json'):
     new=dest/f'page-{page}'/old.parent.name/'ACCEPTED.json';new.parent.mkdir(parents=True,exist_ok=True);new.write_bytes(old.read_bytes())
    progress['current_page']=page;save(dest/'PROGRESS.json',progress)
    try:row=live.synthesize(client,page,sources[page])
    except TerminalBatch as exc:row={'page':page,'status':'generation_failed','error':str(exc)}
    progress['pages'][page]=row;save(dest/f'page-{page}/RESULT.json',row);save(dest/'PROGRESS.json',progress);print(model,page,row['status'],flush=True)
   for path,digest in inputs.items():assert sha(path)==digest,path
   progress['status']='completed'
  except Exception as exc:
   progress.update(status='stopped',error=type(exc).__name__+':'+str(exc));save(dest/'LOCAL_STOP.json',{'error':progress['error'],'traceback':traceback.format_exc()});raise
  finally:client.close();progress['pid']=None;save(dest/'PROGRESS.json',progress)
if __name__=='__main__':
 import sys
 run(sys.argv[1])
