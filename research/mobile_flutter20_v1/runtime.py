"""Local Android build/capture orchestration; no model API calls."""
from pathlib import Path
import base64,json,os,subprocess,time,urllib.request,hashlib,shutil

ROOT=Path(__file__).resolve().parents[2]
N=ROOT/'outputs/mobile-flutter20-v1-20261118'
H=N/'harness'
SDK=Path('$HOME/Library/Application Support/UniUI/flutter')
FLUTTER=str(SDK/'bin/flutter')
ADB='$HOME/Library/Android/sdk/platform-tools/adb'
ENV=dict(os.environ,JAVA_HOME='/Applications/Android Studio.app/Contents/jbr/Contents/Home',
 ANDROID_HOME='$HOME/Library/Android/sdk',
 PUB_CACHE='$HOME/Library/Application Support/UniUI/pub-cache',
 CI='true',FLUTTER_SUPPRESS_ANALYTICS='true')

def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 q=p.with_suffix(p.suffix+'.tmp');q.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n');q.replace(p)

def command(args,log,timeout=1200,cwd=H):
 p=subprocess.run(args,cwd=cwd,env=ENV,capture_output=True,text=True,timeout=timeout)
 Path(log).write_text(p.stdout+'\n'+p.stderr)
 return p.returncode

def registry(entries):
 lib=H/'lib';(lib/'cases').mkdir(exist_ok=True)
 lines=["import 'package:flutter/material.dart';"]
 defs=[]
 for i,(page,arm,source) in enumerate(entries):
  name=f'case_{arm}_{page}.dart';shutil.copyfile(source,lib/'cases'/name)
  lines.append(f"import 'cases/{name}' as c{i};")
  trace='traceKeys: keys, ' if arm!='direct' else ''
  defs.append(f"'{arm}-{page}': (keys, action, input) => c{i}.GeneratedScreen({trace}onAction: action, onInput: input)")
 lines.append('typedef Factory = Widget Function(Map<String,GlobalKey>,void Function(String),void Function(String,String));')
 lines.append('final Map<String,Factory> cases = {'+',\n'.join(defs)+'};')
 (lib/'registry.dart').write_text('\n'.join(lines)+'\n')
 shutil.copyfile(Path(__file__).with_name('harness.dart'),lib/'main.dart')
 manifest=H/'android/app/src/main/AndroidManifest.xml'
 txt=manifest.read_text()
 if 'android.permission.INTERNET' not in txt:
  txt=txt.replace('<application','<uses-permission android:name="android.permission.INTERNET"/>\n    <application',1)
 manifest.write_text(txt)

def build(label):
 log=N/(label+'-build.log')
 if any(p.exists() for p in [log,N/(label+'-BUILD.json'),N/'builds'/label]):
  raise RuntimeError('REFUSE_OVERWRITE_BUILD:'+label)
 code=command([FLUTTER,'--no-version-check','build','apk','--release','--target-platform','android-arm64','--no-pub','--no-tree-shake-icons'],log)
 apk=H/'build/app/outputs/flutter-apk/app-release.apk'
 receipt={'returncode':code,'log':str(log),'apk':str(apk),'apk_sha256':sha(apk) if code==0 else None}
 save(N/(label+'-BUILD.json'),receipt)
 if code:raise RuntimeError('ANDROID_BUILD_FAILED:'+str(log))
 dest=N/'builds'/label;dest.mkdir(parents=True,exist_ok=True);shutil.copyfile(apk,dest/'app.apk')
 return dest/'app.apk'

def install(apk):
 for args in [['shell','wm','size','750x1284'],['shell','wm','density','320'],
  ['shell','settings','put','system','font_scale','1.0'],
  ['shell','am','force-stop','org.uniui.research.mobile_flutter20'],
  ['install','-r',str(apk)],['forward','tcp:18765','tcp:8765'],
  ['shell','am','start','-n','org.uniui.research.mobile_flutter20/.MainActivity']]:
  p=subprocess.run([ADB,'-s','emulator-5554',*args],capture_output=True,text=True,timeout=120)
  if p.returncode:raise RuntimeError(p.stdout+p.stderr)
 for _ in range(60):
  try:
   return json.load(urllib.request.urlopen('http://127.0.0.1:18765/health',timeout=2))
  except Exception:time.sleep(1)
 raise RuntimeError('ANDROID_CAPTURE_SERVER_NOT_READY')

def capture(page,arm,folder,build_receipt):
 folder=Path(folder);out=folder/'render';out.mkdir(parents=True,exist_ok=True)
 result=json.load(urllib.request.urlopen(f'http://127.0.0.1:18765/capture?case={arm}-{page}',timeout=60))
 raw=base64.b64decode(result.pop('png_base64'));(out/'GeneratedScreen.png').write_bytes(raw)
 save(out/'NATIVE_CAPTURE.json',result)
 assert result['width']==375 and result['height']==642 and result['logical_size']==[375.0,642.0]
 errors=result['errors']
 def outside(x):return x['x']<-.5 or x['y']<-.5 or x['x']+x['width']>375.5 or x['y']+x['height']>642.5
 # All arms expose the same Text/EditableText/Icon observations. DSL-only
 # container traces remain additional evidence, never an unequal comparator.
 overflow=[x for x in result['elements'] if outside(x)]
 trace_overflow=[x for x in result['nodes'] if outside(x)]
 scorable=not errors
 save(out/'GeneratedScreen.json',dict(result,typechecked=build_receipt['returncode']==0,
  pageErrors=errors,geometry_pass=not overflow,viewport_overflow=overflow,
  geometry_scope='common Text/EditableText/Icon viewport bounds; not complete container ownership',
  dsl_trace_overflow=trace_overflow,
  build_receipt=build_receipt,screenshot_sha256=hashlib.sha256(raw).hexdigest()))
 record=dict(page=str(page),arm=arm,status='success' if scorable else 'failed',
  build_success=True,render_success=scorable,render_folder=str(folder) if scorable else None,
  geometry_pass=not overflow,dsl_trace_geometry_pass=(not trace_overflow) if arm!='direct' else None,
  geometry_scope='common Text/EditableText/Icon viewport bounds; not complete container ownership',
  errors=errors,backend='FlutterAndroid',source='frozen_v17_transfer' if arm!='direct' else 'fresh_direct')
 save(folder/'RESULT.json',record)
 return record
