"""Freeze same60 RN external comparator; all historical outputs remain read-only."""
from .common import *
from .client import START,END
from html_generation_v5.length_policy_v2 import LADDERS
from datetime import datetime,timezone
import subprocess,shutil,math,sys

def stage():
 assert not (N/'PROTOCOL.json').exists(),'ALREADY_FROZEN'
 N.mkdir(parents=True,exist_ok=True)
 sources=read(SOURCES);assert len(PAGES)==60 and len(set(PAGES))==60
 save(N/'SOURCES.json',{p:sources[p] for p in PAGES});save(N/'COHORT.json',read(FLUTTER/'COHORT.json'))
 rows=[r for r in read(HISTORY)['rows'] if r['page'] in PAGES and r['arm'] in ('full','no_visual_feedback','image_only')]
 assert len(rows)==180 and len({(r['page'],r['arm']) for r in rows})==180
 save(N/'HISTORICAL_ROWS.json',dict(source=str(HISTORY),sha256=sha(HISTORY),rows=rows))
 for p in PAGES:
  src=FLUTTER/'perception'/p/'RESULT.json';receipt=read(src)
  assert receipt['source_sha256']==sources[p]['receipt']['native_content_sha256']
  dest=N/'perception'/p;dest.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dest/'RESULT.json')
  for c in receipt['crops']:assert sha(c['path'])==c['sha256']
 for i in range(2):
  d=N/'workers'/str(i);d.mkdir(parents=True,exist_ok=True)
  if not (d/'expo').exists():subprocess.run(['cp','-cR',str(ROOT/'outputs/mobile-declarui20-v1-20261119/workers'/str(i)/'expo'),str(d/'expo')],check=True)
 runtime=N/'ocr-runtime';runtime.mkdir(exist_ok=True)
 if not (runtime/'ocr-cache').exists():subprocess.run(['cp','-cR',str(FLUTTER/'local-recovery-2/ocr-cache'),str(runtime/'ocr-cache')],check=True)
 save(N/'PERCEPTION_COMPLETE.json',dict(pages=PAGES,reused_source_only=True,source=str(FLUTTER/'PERCEPTION_COMPLETE.json'),sha256=sha(FLUTTER/'PERCEPTION_COMPLETE.json'),platform_specific_descriptions_reused=False))
 save(N/'AUTHORIZATION.json',dict(user='2026-11-24: same60 RN comparison now, full228 external comparator deferred pending results',pages=PAGES,model=MODEL,paid_window=dict(start=START.isoformat(),end=END.isoformat()),max_workers=2,primary_arms=['full','declarui','image_only'],auxiliary=['no_visual_feedback'],original_results_read_only=True,no_replacement=True,no_other_models=True))
 save(N/'OFFICIAL_PROTOCOL.json',dict(endpoint='https://api.deepseek.com/responses',wire_model='deepseek-flash',expected_response_model='deepseek-flash',credential_file='$HOME/.config/deepseek/official.env',exact_snapshot_not_proven=True))
 print('staged60, reused perception only; RN-specific descriptions and code fresh',flush=True)

def freeze():
 assert not (N/'PROTOCOL.json').exists()
 assert read(N/'PREFLIGHT.json')['passed']
 sources=read(N/'SOURCES.json');rows=read(N/'HISTORICAL_ROWS.json')['rows']
 prior=ROOT/'outputs/mobile-declarui20-v1-20261119'
 # Every original RN20 artifact and input is preserved, including author prompts.
 old=read(prior/'CLOSURE.json');old_files=old.get('files',old.get('artifact_bindings',{}));assert old_files
 for f,h in old_files.items():assert sha(f)==h,'RN20_HISTORY_DRIFT:'+f
 original60=read(FLUTTER/'RESULT_BINDINGS_20261124.json')['files']
 for f,h in original60.items():assert sha(f)==h,'FLUTTER60_HISTORY_DRIFT:'+f
 files=list(N.glob('*.json'))+list(Path(__file__).parent.glob('*.py'))
 bindings={f:h for f,h in read(prior/'PROTOCOL.json')['input_bindings'].items() if '/research/' in f or '/src/' in f or '/renderers/' in f or '/external/' in f}
 for f,h in bindings.items():assert sha(f)==h,'FROZEN_DEPENDENCY_DRIFT:'+f
 files += [SOURCES,HISTORY,prior/'CLOSURE.json',FLUTTER/'RESULT_BINDINGS_20261124.json',prior/'UPSTREAM_FREEZE.json',prior/'WEIGHTS.json', (ROOT/'.local/evaluation-vision-ocr-v1').resolve()]
 for p in PAGES:
  e=sources[p]['receipt']
  for k in ('source','native_content','reference'):
   assert sha(e[k])==e[k+'_sha256'];files.append(Path(e[k]))
  f=N/'perception'/p/'RESULT.json';files.append(f);files += [Path(c['path']) for c in read(f)['crops']]
 for row in rows:
  if row['render_folder']:
   d=Path(row['render_folder']);files += [d/'GeneratedScreen.tsx',d/'render/GeneratedScreen.png',d/'render/GeneratedScreen.json']
 for i in range(2):
  for name in ('package.json','package-lock.json','tsconfig.json'):
   f=N/'workers'/str(i)/'expo'/name
   if f.exists():files.append(f)
 # Freeze Python imports loaded by runner/report so nested method dependencies
 # are not omitted just because they were introduced after the original pilot.
 from . import run,report,audit,orchestrate
 for mod in list(sys.modules.values()):
  path=getattr(mod,'__file__',None)
  if path:
   f=Path(path).resolve()
   if f.is_file() and (str(ROOT/'research') in str(f) or str(ROOT/'src') in str(f)):files.append(f)
 for f in files:bindings[str(f)]=sha(f)
 count=sum(max(1,math.ceil(len(read(N/'perception'/p/'RESULT.json')['crops'])/9)) for p in PAGES)
 protocol=dict(run_root=str(N),models=[MODEL],pages=PAGES,arms=['declarui'],max_concurrency=2,logical_cap=count+240,physical_cap=3*(count+240),length_ladders=LADDERS,official_protocol=str(N/'OFFICIAL_PROTOCOL.json'),input_bindings=bindings,time_window=dict(start=START.isoformat(),end=END.isoformat()),canvas_by_page={p:sources[p]['receipt']['canvas'] for p in PAGES},model_call_plan=dict(component_description_batches=count,initial_generation=60,compiler_repairs_max=180),sdk_retries=0,selection='Exact same60 source-only stratified list as Flutter60, no replacements or score selection',history_read_only=True,adaptations=[
 'Same original DeclarUI SwinB/SAM perception reused byte-for-byte for same source pixels; no Flutter descriptions/code reused.',
 'Original RN component/type and RN_gpt/compile-repair templates; same single-page PTG and original RN20 import/resource/JSON contracts.',
 'Source-specific375x642/650/797 canvas from unchanged crops for every method; no generated-output-based cropping.',
 'At most3 format/compiler/execution corrections after initial code; no visual-feedback search or score reranking.',
 'Same frozen RN Expo Web evaluator and14metrics; constraint conformance separate from safe render availability.',
 'Original full/no_visual_feedback/Direct(image_only) rows reused with failures and their original request budgets retained; no equal-budget or identical server snapshot claim.',
 'Source adapterv22 corrected3 missing initial inputs is a separate pending versioned validation; original full failures are not silently replaced.',
 'OCR retries only local same-image/binary/config e5rt(13) or exact nilError, max3attempts; original raw outputs retained.'
 ])
 save(N/'PROTOCOL.json',protocol);save(N/'HISTORY_AUDIT.json',dict(passed=True,rn20_sealed_files=len(old_files),flutter60_result_bindings=len(original60),reused_rows=180))
 save(N/'ACTIVE_HANDOFF.json',dict(status='prepared',pages=PAGES,protocol=str(N/'PROTOCOL.json'),deadline=END.isoformat(),original_results_read_only=True))
 print('frozen',len(bindings),'inputs;',count,'component batches;60 initial;max180 correction stages',flush=True)
if __name__=='__main__':
 import sys
 (stage if sys.argv[1]=='stage' else freeze)()
