#!/usr/bin/env python3
"""Build/capture an ArkUI component in an independent API26 runner, no model calls."""
import argparse,json,os,subprocess,shutil,time,hashlib,fcntl
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('component',type=Path);p.add_argument('--clt',type=Path,default=os.environ.get('DEVECO_CLT'));p.add_argument('--project',type=Path,default=Path(__file__).resolve().parents[1]/'renderers/arkts-runner');p.add_argument('--output',type=Path,required=True);p.add_argument('--width',type=int,default=320);p.add_argument('--height',type=int,default=160);p.add_argument('--device');p.add_argument('--build-only',action='store_true');a=p.parse_args()
assert a.clt,'Set DEVECO_CLT or --clt to installed HarmonyOS API26 Command Line Tools'
a.clt=a.clt.resolve();a.project=a.project.resolve();a.output=a.output.resolve();a.output.mkdir(parents=True,exist_ok=False)
assert a.build_only or a.device,'Provide --device from hdc list targets, or --build-only'
lock=(a.project/'.runner.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def run(cmd,name,timeout=180):
 r=subprocess.run(list(map(str,cmd)),cwd=a.project,capture_output=True,text=True,timeout=timeout)
 (a.output/(name+'.log')).write_text(r.stdout+'\n'+r.stderr)
 if r.returncode or '[Fail]' in r.stdout:raise RuntimeError(name+' failed; see '+str(a.output/(name+'.log')))
 return r
src=a.project/'entry/src/main/ets/pages/GeneratedScreen.ets';index=src.with_name('Index.ets');before=src.read_bytes();ibefore=index.read_bytes()
try:
 shutil.copyfile(a.component,src)
 index.write_text("import { GeneratedScreen } from './GeneratedScreen';\n@Entry\n@Component\nstruct Index { build() { Stack({alignContent:Alignment.TopStart}) { GeneratedScreen() }.width("+str(a.width)+").height("+str(a.height)+").id('benchmark-root').expandSafeArea([SafeAreaType.SYSTEM],[SafeAreaEdge.TOP,SafeAreaEdge.BOTTOM]) } }\n")
 run([a.clt/'bin/ohpm','install'],'dependencies')
 run([a.clt/'bin/hvigorw','assembleHap','--mode','module','-p','module=entry@default','-p','product=default','-p','buildMode=debug','--parallel','--incremental'],'build')
 hap=a.project/'entry/build/default/outputs/default/entry-default-unsigned.hap';assert hap.is_file()
 shutil.copyfile(hap,a.output/'application.hap')
 result={'built':True,'source_sha256':hashlib.sha256(a.component.read_bytes()).hexdigest(),'capture':False,'new_model_calls':0}
 if not a.build_only:
  hdc=a.clt/'sdk/default/openharmony/toolchains/hdc'
  def device(args,name):return run([hdc,'-t',a.device,*args],name,90)
  device(['install',str(hap)],'install');device(['shell','aa','start','-b','com.uniui.replication','-a','EntryAbility'],'launch');time.sleep(2)
  remote='/data/local/tmp/uniui-replication.png'
  device(['shell','uitest','screenCap','-p',remote],'capture');device(['file','recv',remote,str(a.output/'native.png')],'receive')
  device(['shell','uitest','dumpLayout','-p','/data/local/tmp/uniui-replication.json','-b','com.uniui.replication','-a'],'layout')
  device(['file','recv','/data/local/tmp/uniui-replication.json',str(a.output/'layout.json')],'receive-layout')
  from PIL import Image
  with Image.open(a.output/'native.png') as im:
   # Require a configured fullscreen emulator, never register/align to the reference.
   assert im.size==(2*a.width,2*a.height),'Configure emulator to 2x logical canvas / 320dpi, fullscreen'
   im.convert('RGB').resize((a.width,a.height),Image.Resampling.LANCZOS).save(a.output/'GeneratedScreen.png')
  result.update(capture=True,identity_review_required=True)
 (a.output/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
finally:
 src.write_bytes(before);index.write_bytes(ibefore)
