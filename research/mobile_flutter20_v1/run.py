"""Explicit bounded phases; API generation only in `direct` phase."""
from pathlib import Path
import argparse,concurrent.futures,fcntl,json,shutil,subprocess,traceback
from .runtime import ROOT,N,H,SDK,ENV,read,save,sha,registry,build,install,capture

def export():
 from .compiler import compile_flutter
 entries=[]
 for item in read(N/'REUSE_SELECTION.json'):
  page=item['page']
  for arm,source in item['arms'].items():
   original=Path(source['folder'])/'unified-dsl.json'
   folder=N/'pages'/page/arm;folder.mkdir(parents=True,exist_ok=True)
   code,proof=compile_flutter(read(original));proof.update(original_path=str(original),original_file_sha256=sha(original))
   (folder/'GeneratedScreen.dart').write_text(code);save(folder/'COMPILE_PROOF.json',proof)
   entries.append((page,arm,folder/'GeneratedScreen.dart'))
 registry(entries);print('Exported',len(entries),'unchanged DSL inputs',flush=True)

def analyze(source,folder):
 folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
 # Concurrent pages must never share an analyzer target.
 import hashlib
 identity=hashlib.sha256(str(folder.resolve()).encode()).hexdigest()[:16]
 target=H/'lib/cases'/('analyze_'+identity+'.dart')
 shutil.copyfile(source,target)
 proc=subprocess.run([str(SDK/'bin/cache/dart-sdk/bin/dart'),'analyze','--format=machine',str(target)],
  cwd=H,env=ENV,capture_output=True,text=True,timeout=120)
 log=proc.stdout+'\n'+proc.stderr;(folder/'dart-analyze.log').write_text(log)
 errors=[s for s in log.splitlines() if s.startswith('ERROR|')]
 passed=not errors and proc.returncode in (0,1,2)
 result={'passed':passed,'returncode':proc.returncode,'errors':errors,'source_sha256':sha(source),'log':str(folder/'dart-analyze.log')}
 save(folder/'DART_ANALYSIS.json',result);return result

def direct_one(page):
 from .direct import generate
 from .client import WindowClosed
 dest=N/'pages'/page/'direct';dest.mkdir(parents=True,exist_ok=True)
 if (dest/'GENERATION.json').exists() or (dest/'RESULT.json').exists():return
 try:
  first=generate(page);chosen=first;first_build=None
  if first['validation']['passed']:
   check=analyze(first['dart_path'],dest/'initial');first_build=check['passed']
   if not check['passed'] and check['errors']:
    chosen=generate(page,compile_errors=check['errors'])
    if chosen['validation']['passed']:check=analyze(chosen['dart_path'],dest/'repair')
    else:check={'passed':False,'errors':chosen['validation']['issues']}
  else:check={'passed':False,'errors':first['validation']['issues']}
  receipt=dict(page=page,arm='direct',chosen=chosen['dart_path'],
   source_sha256=chosen.get('dart_sha256'),analysis_pass=check['passed'],
   first_build_success=first_build,initial_generation_success=first['first_attempt_generation_success'],
   first_transport_attempt_success=first['first_transport_attempt_success'],
   compiler_repair=chosen['phase']=='repair',errors=check['errors'])
  save(dest/'GENERATION.json',receipt)
  if not check['passed']:
   save(dest/'RESULT.json',dict(receipt,status='failed',failure_stage='dart_static_or_compile',
    build_success=False,render_success=False,render_folder=None,geometry_pass=None))
  print('direct',page,'analysis',check['passed'],'repair',receipt['compiler_repair'],flush=True)
 except WindowClosed:
  save(N/'DISPATCH_STOP.json',{'reason':'night_window_closed'});raise
 except Exception as exc:
  save(dest/'RUN_ERROR.json',{'error':str(exc),'traceback':traceback.format_exc()})
  save(N/'DISPATCH_STOP.json',{'reason':'direct_exception','page':page,'error':str(exc)})
  raise

def direct():
 with (N/'direct-run.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
   pending={pool.submit(direct_one,str(i)) for i in range(1,3)};next_page=3
   while pending:
    done,pending=concurrent.futures.wait(pending,return_when=concurrent.futures.FIRST_COMPLETED)
    for future in done:future.result()
    while len(pending)<2 and next_page<=20 and not (N/'DISPATCH_STOP.json').exists():
     pending.add(pool.submit(direct_one,str(next_page)));next_page+=1

def render(label,arms,development=False):
 entries=[]
 for page in map(str,range(1,21)):
  for arm in arms:
   folder=N/'pages'/page/arm
   if arm=='direct':
    receipt=read(folder/'GENERATION.json')
    if not receipt['analysis_pass']:continue
    source=Path(receipt['chosen']);assert sha(source)==receipt['source_sha256']
   else:source=folder/'GeneratedScreen.dart'
   entries.append((page,arm,source))
 registry(entries)
 apk=build(label);receipt=read(N/(label+'-BUILD.json'));health=install(apk)
 assert set(health['cases'])=={arm+'-'+p for p,arm,_ in entries}
 for page,arm,source in entries:
  dest=(N/'development'/label/'pages'/page/arm) if development else N/'pages'/page/arm
  if (dest/'RESULT.json').exists():raise RuntimeError('CAPTURE_EXISTS:'+str(dest))
  result=capture(page,arm,dest,receipt)
  result['generated_source_sha256']=sha(source)
  if arm=='direct':
   generated=read(N/'pages'/page/arm/'GENERATION.json')
   for key in ['first_build_success','initial_generation_success','compiler_repair','first_transport_attempt_success']:
    result[key]=generated[key]
  save(dest/'RESULT.json',result)
  print('capture',page,arm,result['status'],'geometry',result['geometry_pass'],flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['export','direct','render']);p.add_argument('--label',default='final-v1');p.add_argument('--arms',nargs='+',default=['full','no_visual_feedback','direct']);p.add_argument('--development',action='store_true');a=p.parse_args()
 if a.phase=='export':export()
 elif a.phase=='direct':direct()
 else:render(a.label,a.arms,a.development)
