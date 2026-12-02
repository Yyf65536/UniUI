"""Feedback plus baseline, then two baselines; shared API max2, hard cutoff."""
from .common import *
import subprocess,fcntl,traceback

def main():
 with (N/'orchestrator.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  protocol=read(N/'PROTOCOL.json');assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
  env=dict(os.environ,PYTHONPATH=PYTHONPATH,PYTHONDONTWRITEBYTECODE='1')
  children=[]
  assert not (N/'ALL_REQUESTS.jsonl').exists(),'FRESH_ORCHESTRATION_ONLY'
  for module in ('feedback','baselines'):
   f=(N/(module+'-run.log')).open('x')
   proc=subprocess.Popen([str(PY),'-u','-m','mobile_flutter60_v1.'+module],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT)
   children.append((module,proc,f))
  save(N/'ACTIVE_HANDOFF.json',dict(status='running',pid=os.getpid(),children={m:p.pid for m,p,_ in children},deadline=protocol['time_window']['end'],updated=now()))
  codes={}
  for module,proc,f in children:codes[module]=proc.wait();f.close()
  save(N/'GENERATION_EXIT.json',dict(codes=codes,updated=now()))
  if any(codes.values()):
   save(N/'ACTIVE_HANDOFF.json',dict(status='stopped_review_required',codes=codes,updated=now()));return
  # Offline work remains allowed after paid cutoff. Each stage is a separate
  # process so network-denying metric code cannot affect the prior API workers.
  for module in ('render','report','audit'):
   with (N/(module+'-run.log')).open('x') as f:
    code=subprocess.run([str(PY),'-u','-m','mobile_flutter60_v1.'+module],cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
   if code:
    save(N/'ACTIVE_HANDOFF.json',dict(status='offline_stage_failed',stage=module,returncode=code,updated=now()));return
  save(N/'ACTIVE_HANDOFF.json',dict(status='complete_audited_pending_handoff',updated=now()))
if __name__=='__main__':main()
