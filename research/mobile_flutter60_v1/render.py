"""Native compile/capture all five fixed arms; no provider calls or score selection."""
from .common import *
from . import runtime as rt
from mobile_flutter20_v1.compiler import compile_flutter
from viewport_v4.gates import gate
from .emitter import capture as dynamic_capture
from PIL import Image,ImageChops
import fcntl,shutil,traceback
ARMS=['flutter_feedback','declarui','direct','no_visual_feedback','rn_transfer']

def candidates():
 history=read(DATA/'metrics/RESULTS.json')['rows'];ix={(r['page'],r['arm']):r for r in history};rows=[]
 for p in PAGES:
  for arm in ARMS:
   rec=dict(page=p,model=MODEL,arm=arm,status='not_run',render_folder=None,metrics=None,source=None)
   if arm=='flutter_feedback':
    f=N/'pages'/p/'feedback/RESULT.json'
    if f.exists():
     rec.update(read(f))
     if rec['status']=='success':rec.update(source=str(Path(rec['render_folder'])/'GeneratedScreen.dart'),dynamic_folder=rec['render_folder'])
   elif arm in ('direct','declarui'):
    f=N/'pages'/p/arm/'GENERATION.json'
    if f.exists():
     gen=read(f);rec.update(gen,status='pending_render' if gen['chosen'] else 'failed',source=gen['chosen'],failure_stage=None if gen['chosen'] else 'code_generation_or_analysis')
   else:
    initial=N/'pages'/p/'initial'
    if not initial.exists():rec.update(status='failed',failure_stage='historical_upstream_initial_unavailable',upstream_error=ix[p,'no_visual_feedback']['error'])
    elif arm=='no_visual_feedback':rec.update(status='pending_render',source=str(initial/'GeneratedScreen.dart'),dynamic_folder=str(initial))
    else:
     original=ix[p,'full'];rec['historical_row']=original
     if original['status']!='success':rec.update(status='failed',failure_stage='historical_rn_refined_unavailable')
     else:
      source=Path(original['render_folder']);dest=N/'pages'/p/'rn-transfer'
      assert not dest.exists();dest.mkdir(parents=True)
      dsl=read(source/'unified-dsl.json');code,proof=compile_flutter(dsl)
      (dest/'GeneratedScreen.dart').write_text(code)
      for name in ('unified-dsl.json','shallow.json','local.json'):shutil.copyfile(source/name,dest/name)
      save(dest/'COMPILE_PROOF.json',proof);save(dest/'REUSE.json',dict(source=str(source),dsl_sha256=sha(source/'unified-dsl.json')))
      cap=dynamic_capture(dsl,dest,'transfer-'+p);save(dest/'STRONG_GATE.json',gate(dsl,cap))
      rec.update(status='pending_render',source=str(dest/'GeneratedScreen.dart'),dynamic_folder=str(dest))
   rows.append(rec)
 save(N/'RENDER_CANDIDATES.json',rows);return rows

def main():
 assert not (N/'RENDER_ROWS.json').exists()
 with (ROOT/'.local/mobile-android-capture.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  from mobile_flutter_canvas_v2 import runtime as dynamic
  dynamic.install(CANVAS/'builds/variable-canvas-observer/app.apk')
  rows=candidates();entries=[(r['page'],r['arm'],Path(r['source'])) for r in rows if r['source']]
  # Remove obsolete temporary analyzer targets from this run's build harness only.
  for f in (rt.H/'lib/cases').glob('*.dart'):f.unlink()
  rt.registry(entries);apk=rt.build('final-static');health=rt.install(apk);proof=read(N/'final-static-BUILD.json')
  assert len(health['cases'])==len(entries)
  parity=[];output=[]
  for row in rows:
   p,arm=row['page'],row['arm'];dest=N/'captures'/arm/p
   if row['source']:
    try:
     result=rt.capture(p,arm,dest,proof);row.update(result,source_sha256=sha(row['source']))
     shutil.copyfile(row['source'],dest/'GeneratedScreen.dart')
     if row.get('dynamic_folder'):
      with Image.open(Path(row['dynamic_folder'])/'render/GeneratedScreen.png') as a,Image.open(dest/'render/GeneratedScreen.png') as b:
       same=ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox() is None
      parity.append(dict(page=p,arm=arm,pixel_identical=same));assert same,'STATIC_DYNAMIC_PIXEL_MISMATCH'
     if arm not in ('direct','declarui'):
      g=read(Path(row['dynamic_folder'])/'STRONG_GATE.json');save(dest/'STRONG_GATE.json',g)
      row.update(strict_geometry_pass=g['geometry_check_passed'],strict_geometry_issues=g['issues'])
    except Exception as exc:
     error=dict(type=type(exc).__name__,detail=str(exc),traceback=traceback.format_exc());save(dest/'CAPTURE_ERROR.json',error)
     row.update(status='failed',failure_stage='native_capture',render_folder=None,metrics=None,error=error)
   save(dest/'RESULT.json',row);output.append(row);save(N/'RENDER_PARTIAL.json',output)
   print('render',p,arm,row['status'],flush=True)
  save(N/'FINAL_STATIC_VALIDATION.json',dict(passed=all(x['pixel_identical'] for x in parity),parity=parity,compiled_cases=len(entries),total_cells=300))
  save(N/'RENDER_ROWS.json',output)
if __name__=='__main__':main()
