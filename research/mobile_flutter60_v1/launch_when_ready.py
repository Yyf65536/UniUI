"""Current-task continuation only: freeze after local perception, then one bounded run."""
from .common import *
from .client import window
import time,subprocess,fcntl

def main():
 with (N/'launch.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  assert not (N/'PROTOCOL.json').exists() and not (N/'ALL_REQUESTS.jsonl').exists()
  start=time.monotonic()
  while not (N/'PERCEPTION_COMPLETE.json').exists():
   window()
   if time.monotonic()-start>3600:raise RuntimeError('LOCAL_PERCEPTION_NOT_READY_AFTER_ONE_HOUR')
   time.sleep(10)
  from .prepare import freeze
  freeze()
  from .orchestrate import main as run
  run()
if __name__=='__main__':main()
