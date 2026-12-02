from .common import *
from datetime import datetime,timezone
import subprocess,fcntl
PY=ROOT/'.local/perceptual-metrics-venv/bin/python'
def main():
 with (N/'orchestrator.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',PYTHONPATH='research:src:.local/viewport-v3-deps')
  for stage in ('run','report','audit'):
   with (N/(stage+'.log')).open('x') as log:
    p=subprocess.Popen([str(PY),'-u','-m','mobile_declarui60_v1.'+stage],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
    save(N/'ACTIVE_HANDOFF.json',dict(status='running_'+stage,pid=os.getpid(),child_pid=p.pid,deadline=read(N/'PROTOCOL.json')['time_window']['end'],updated=datetime.now(timezone.utc).isoformat()))
    code=p.wait()
   save(N/(stage.upper()+'_EXIT.json'),dict(returncode=code,updated=datetime.now(timezone.utc).isoformat()))
   if code:
    save(N/'ACTIVE_HANDOFF.json',dict(status='stopped_review_required',stage=stage,returncode=code,log=str(N/(stage+'.log')),updated=datetime.now(timezone.utc).isoformat()));return
if __name__=='__main__':main()
