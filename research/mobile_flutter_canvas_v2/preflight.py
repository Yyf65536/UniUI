"""All20 render parity + all57 available candidate60 initial DSL native checks."""
from .common import *
from . import runtime as rt
from mobile_flutter20_v1.compiler import compile_flutter,validate_dsl
from viewport_v4.gates import gate
from PIL import Image,ImageChops
import fcntl,urllib.request,base64,hashlib,traceback

def capture(dsl,folder,label):
 folder.mkdir(parents=True,exist_ok=False)
 code,proof=compile_flutter(dsl);(folder/'GeneratedScreen.dart').write_text(code);save(folder/'COMPILE_PROOF.json',proof);save(folder/'unified-dsl.json',dsl)
 req=urllib.request.Request('http://127.0.0.1:18769/capture?case='+label,data=json.dumps({'dsl':dsl}).encode(),headers={'Content-Type':'application/json'})
 raw=json.load(urllib.request.urlopen(req,timeout=60));assert raw.pop('dsl_received')==dsl
 out=folder/'render';out.mkdir();img=base64.b64decode(raw.pop('png_base64'));(out/'GeneratedScreen.png').write_bytes(img);save(out/'NATIVE_CAPTURE.json',raw)
 assert [raw['width'],raw['height']]==raw['logical_size']==dsl['canvas'],'SOURCE_CANVAS_MISMATCH'
 assert raw['errors']==[],'NATIVE_RENDER_ERRORS'
 geo=[dict(id=x['id'],box=[x['x'],x['y'],x['x']+x['width'],x['y']+x['height']]) for x in raw['nodes']]
 expected={x['id'] for x in validate_dsl(dsl)}|{c['id'] for c in dsl['components']}
 assert expected<={x['id'] for x in geo},'MISSING_NATIVE_TRACE'
 diag=dict(raw,typechecked=True,pageErrors=[],diagnostics=dict(dslGeometry=geo,dslTextFragments=raw['text_fragments']),screenshot_sha256=hashlib.sha256(img).hexdigest())
 save(out/'GeneratedScreen.json',diag);save(folder/'STRONG_GATE.json',gate(dsl,diag))
 return folder

def main():
 assert not (N/'ADAPTER_PREFLIGHT.json').exists()
 with (ROOT/'.local/mobile-android-capture.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  assert read(PRIOR/'FINAL_STATIC_VALIDATION.json')['passed'],'FINISH_NATIVE20_STATIC_FIRST'
  print(rt.install(N/'builds/variable-canvas-observer/app.apk'),flush=True)
  parity=[]
  for i in range(1,21):
   p=str(i);source=PRIOR/'pages'/p/'initial';folder=capture(read(source/'unified-dsl.json'),N/'parity20'/p,'parity-'+p)
   with Image.open(source/'render/GeneratedScreen.png') as a,Image.open(folder/'render/GeneratedScreen.png') as b:equal=ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox() is None
   parity.append(dict(page=p,pixel_identical=equal));print('parity',p,equal,flush=True)
  assert all(x['pixel_identical'] for x in parity),'VARIABLE_VIEWPORT_CHANGED_OLD_RENDERING'
  candidate=read(ROOT/'outputs/mobile-transfer60-design-20261118/FLUTTER60_READINESS_20261121.json')['rows'];results=[]
  for row in candidate:
   p=row['page'];result=dict(row)
   if not row['initial_dsl_available']:result.update(status='upstream_initial_unavailable',scorable=False)
   else:
    source=Path(row['initial_folder']);folder=N/'candidate60-initial'/p
    try:
     dsl=read(source/'unified-dsl.json');assert dsl['canvas']==row['canvas']
     capture(dsl,folder,'initial-'+p)
     result.update(status='success',scorable=True,render_folder=str(folder),strict_geometry_pass=read(folder/'STRONG_GATE.json')['geometry_check_passed'])
    except Exception as exc:
     result.update(status='failed',scorable=False,error=type(exc).__name__+':'+str(exc));save(N/'errors'/(p+'.json'),dict(result,traceback=traceback.format_exc()))
   results.append(result);save(N/'PARTIAL.json',results);print('initial',p,result['status'],flush=True)
  save(N/'ADAPTER_PREFLIGHT.json',dict(passed=all(x['pixel_identical'] for x in parity) and all(x['status'] in ('success','upstream_initial_unavailable') for x in results),
   parity20=parity,cohort60=results,paid_calls=0,scope='Offline backend readiness only; no60 feedback/baseline generation/scoring; original denominator60 retained',
   original_dsl_runtime_sha256=sha(ROOT/'research/mobile_flutter20_v1/dsl_runtime.dart'),actual_runtime_sha256=sha(H/'lib/dsl_runtime.dart')))
if __name__=='__main__':main()
