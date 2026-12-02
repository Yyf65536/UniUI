"""Local native Android rendering, no paid APIs and no output editing."""
from .common import *
from .runtime import registry,build,install,capture
import fcntl,shutil,argparse

def main(label,pages):
 lock=(ROOT/'.local/mobile-android-capture.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 entries=[]
 for p in pages:
  row=read(N/'pages'/p/'GENERATION.json')
  if row['chosen']:
   assert sha(row['chosen'])==row['source_sha256']
   if (N/'pages'/p/'RESULT.json').exists():continue
   entries.append((p,'declarui',Path(row['chosen'])))
 if not entries:return
 registry(entries);apk=build(label);receipt=read(N/(label+'-BUILD.json'));health=install(apk)
 assert set(health['cases'])=={a+'-'+p for p,a,s in entries}
 for p,arm,source in entries:
  folder=N/'pages'/p/label;folder.mkdir(parents=True,exist_ok=False)
  shutil.copyfile(source,folder/'GeneratedScreen.dart')
  try:result=capture(p,arm,folder,receipt)
  except Exception as error:
   evidence=dict(type=type(error).__name__,message=str(error))
   if hasattr(error,'read'):evidence['native_response']=error.read().decode('utf-8',errors='replace')
   save(folder/'CAPTURE_ERROR.json',evidence)
   result=dict(page=p,arm=arm,status='failed',failure_stage='native_capture',backend='FlutterAndroid',build_success=True,render_success=False,render_folder=None,geometry_pass=None,error=evidence)
  generation=read(N/'pages'/p/'GENERATION.json')
  result.update({k:v for k,v in generation.items() if k not in ('chosen','history')})
  save(folder/'RESULT.json',result);save(N/'pages'/p/'RESULT.json',result)
  print('capture',p,result['status'],'geometry',result['geometry_pass'],'constraints',result['constraint_pass'],flush=True)
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--label',required=True);parser.add_argument('--pages',nargs='+',default=PAGES);args=parser.parse_args();main(args.label,args.pages)
