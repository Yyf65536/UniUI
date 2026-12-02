"""Finish already-authorized bounded probes, serializing shared renderer use."""
import os,time,subprocess,traceback
from pathlib import Path
from viewport_v4.common import read,save,ROOT
from .prepare import N
from .finish import main as audit

def main():
 save(N/'CONTINUATION.json',{'status':'running','pid':os.getpid(),'scope':'wait for initial and GLM map run; conditionally run fixed373/21 DeepSeek format repair; audit; no new scope/caps'})
 try:
  while read(N/'ACTIVE_HANDOFF.json').get('status')=='running':time.sleep(5)
  p=N/'map-json-repair-2/glm-5.3-flash/PROGRESS.json'
  while p.exists() and read(p)['status']=='running':time.sleep(5)
  old=read(N/'deepseek-v4.1-flash/PROGRESS.json')
  eligible=[p for p in ['373','21'] if old['pages'].get(p,{}).get('status')=='generation_failed' and old['pages'][p].get('error','').startswith('STRUCTURAL_CORRECTION_EXHAUSTED')]
  if old['status']=='completed' and eligible:
   cmd=[str(ROOT/'.local/element-eval-venv/bin/python'),'-m','viewport_v5.map_run_v2','deepseek-v4.1-flash']
   result=subprocess.run(cmd,cwd=ROOT,env=dict(os.environ))
   if result.returncode:print('DeepSeek repair stopped; preserve and audit current denominator',flush=True)
  audit();save(N/'CONTINUATION.json',{'status':'completed','pid':None})
 except Exception as exc:
  save(N/'CONTINUATION.json',{'status':'stopped','pid':None,'error':type(exc).__name__+':'+str(exc),'traceback':traceback.format_exc()});raise
if __name__=='__main__':main()
