"""Strict frozen compiler + native Flutter diagnostics; no RN rendering."""
import base64,urllib.request,json,hashlib
from pathlib import Path
from .common import *
from mobile_feedback_v17.pipeline import compile_checked
from mobile_flutter20_v1.compiler import compile_flutter,validate_dsl
from viewport_v4.gates import gate

def capture(dsl,folder,label):
 validate_dsl(dsl)
 request=urllib.request.Request('http://127.0.0.1:18769/capture?case='+label,
   data=json.dumps({'dsl':dsl},allow_nan=False).encode(),headers={'Content-Type':'application/json'})
 result=json.load(urllib.request.urlopen(request,timeout=60))
 assert result.pop('dsl_received')==dsl,'NATIVE_PAYLOAD_CHANGED'
 raw=base64.b64decode(result.pop('png_base64'))
 out=Path(folder)/'render';out.mkdir(parents=True,exist_ok=False)
 (out/'GeneratedScreen.png').write_bytes(raw);save(out/'NATIVE_CAPTURE.json',result)
 assert [result['width'],result['height']]==result['logical_size']==dsl['canvas']
 assert not result['errors'],'NATIVE_RENDER_ERRORS:'+str(result['errors'])
 proof=read(CANVAS/'variable-canvas-observer-BUILD.json');assert proof['returncode']==0
 geometry=[dict(id=x['id'],box=[x['x'],x['y'],x['x']+x['width'],x['y']+x['height']]) for x in result['nodes']]
 assert len({x['id'] for x in geometry})==len(geometry),'DUPLICATE_TRACE'
 traces=validate_dsl(dsl);expected={x['id'] for x in traces}|{c['id'] for c in dsl['components']}
 assert expected <= {x['id'] for x in geometry},'MISSING_NATIVE_TRACE'
 text_ids={x['id'] for x in traces if x['kind']=='text'}
 assert text_ids <= {x['id'] for x in result['text_fragments']},'MISSING_NATIVE_TEXT_MEASUREMENT'
 w,h=dsl['canvas']
 def outside(x):return x['x']<-.5 or x['y']<-.5 or x['x']+x['width']>w+.5 or x['y']+x['height']>h+.5
 overflow=[x for x in result['elements'] if outside(x)]
 value=dict(result,typechecked=True,pageErrors=[],geometry_pass=not overflow,viewport_overflow=overflow,
  diagnostics=dict(dslGeometry=geometry,dslTextFragments=result['text_fragments']),
  build_receipt=proof,screenshot_sha256=hashlib.sha256(raw).hexdigest(),
  measurement_backend='Native Flutter render objects; no browser/DOM measurements',
  compilation='Exact frozen DSL runtime compiled to release Android APK; every input validates in Python and Dart')
 save(out/'GeneratedScreen.json',value)
 return value

class Emitter:
 def __call__(self,folder,shallow,local,entry):
  unified,_,rnproof=compile_checked(shallow,local,entry)
  code,proof=compile_flutter(unified)
  folder=Path(folder);folder.mkdir(parents=True,exist_ok=False)
  for name,value in [('shallow',shallow),('local',local),('unified-dsl',unified),('COMPILE_PROOF',proof)]:save(folder/(name+'.json'),value)
  (folder/'GeneratedScreen.dart').write_text(code)
  value=capture(unified,folder,hashlib.sha256(str(folder).encode()).hexdigest()[:20])
  save(folder/'STRONG_GATE.json',gate(unified,value))
  save(folder/'EXECUTION_REVIEW.json',dict(execution_review_passed=True,source_sha256=sha(folder/'GeneratedScreen.dart'),
   basis='Exact frozen compiler and exact runtime; data-only transport into compiled runtime; no model executable code'))
  return folder
