"""Offline exact-pixel equivalence of static canvas routing before paid work."""
from .common import *
from . import runtime as rt
from PIL import Image,ImageChops
import fcntl,shutil

def main():
 assert not (N/'STATIC_PREFLIGHT.json').exists()
 sources=read(SOURCES);chosen={}
 for p in PAGES:
  h=sources[p]['receipt']['canvas'][1]
  if h not in chosen and (N/'pages'/p/'initial').exists():chosen[h]=p
 assert set(chosen)=={642,650,797}
 with (ROOT/'.local/mobile-android-capture.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  entries=[(p,'initial',N/'pages'/p/'initial/GeneratedScreen.dart') for p in chosen.values()]
  rt.registry(entries);apk=rt.build('static-preflight');rt.install(apk);proof=read(N/'static-preflight-BUILD.json');checks=[]
  for p,arm,src in entries:
   dest=N/'static-preflight'/p;r=rt.capture(p,arm,dest,proof)
   with Image.open(N/'pages'/p/'initial/render/GeneratedScreen.png') as a,Image.open(dest/'render/GeneratedScreen.png') as b:
    same=ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox() is None
   checks.append(dict(page=p,canvas=sources[p]['receipt']['canvas'],pixel_identical=same,errors=r['errors']))
  save(N/'STATIC_PREFLIGHT.json',dict(passed=all(x['pixel_identical'] and not x['errors'] for x in checks),checks=checks,paid_calls=0))
  assert read(N/'STATIC_PREFLIGHT.json')['passed']
  # Restore native observer for the forthcoming feedback run.
  from mobile_flutter_canvas_v2 import runtime as dynamic
  dynamic.install(CANVAS/'builds/variable-canvas-observer/app.apk')
 print('Static viewport preflight passed',flush=True)
if __name__=='__main__':main()
