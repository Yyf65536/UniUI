"""Prepare exact initial checkpoints and freeze the bounded60 protocol."""
from .common import *
from .client import START,END
from html_generation_v5.length_policy_v2 import LADDERS
import shutil

def initials():
 assert not (N/'PROTOCOL.json').exists()
 rows=read(N/'INITIAL_SELECTION.json')['rows'];records=[]
 for row in rows:
  p=row['page']
  if not row['initial_dsl_available']:
   records.append(dict(page=p,status='historical_upstream_failure'));continue
  source=Path(row['initial_folder']);native=CANVAS/'candidate60-initial'/p;target=N/'pages'/p/'initial'
  assert read(native/'unified-dsl.json')==read(source/'unified-dsl.json')
  shutil.copytree(native,target)
  for name in ('shallow.json','local.json'):shutil.copyfile(source/name,target/name)
  cap=read(target/'render/GeneratedScreen.json');w,h=read(SOURCES)[p]['receipt']['canvas']
  outside=lambda x:x['x']<-.5 or x['y']<-.5 or x['x']+x['width']>w+.5 or x['y']+x['height']>h+.5
  overflow=[x for x in cap['elements'] if outside(x)];cap.update(geometry_pass=not overflow,viewport_overflow=overflow,
   geometry_scope='common Text/EditableText/Icon viewport bounds, same0.5 tolerance as20; strong DSL ownership gate separate')
  save(target/'render/GeneratedScreen.json',cap)
  records.append(dict(page=p,status='copied_initial',source=str(source),native_source=str(native),dsl_sha256=sha(source/'unified-dsl.json'),png_sha256=sha(native/'render/GeneratedScreen.png'),native_capture_sha256=sha(native/'render/GeneratedScreen.json')))
 save(N/'INITIAL_REUSE.json',records)

def freeze():
 assert not (N/'PROTOCOL.json').exists();assert read(N/'PERCEPTION_COMPLETE.json')['pages']==PAGES
 assert read(N/'STATIC_PREFLIGHT.json')['passed'] and read(N/'OFFLINE_CONTRACT_TESTS.json')['passed'] and read(N/'ARITHMETIC_CONTRACT_TESTS.json')['passed']
 from .audit import validate_assets
 save(N/'UPSTREAM_ASSET_AUDIT.json',validate_assets())
 count=sum(max(1,(len(read(N/'perception'/p/'RESULT.json')['crops'])+8)//9) for p in PAGES)
 save(N/'OFFICIAL_PROTOCOL.json',dict(endpoint='https://api.deepseek.com/responses',wire_model='deepseek-flash',expected_response_model='deepseek-flash',immutable_snapshot_unproven=True))
 files=list(Path(__file__).parent.glob('*.py'))+[Path(__file__).with_name('harness.dart')]
 inherited=read(PILOT/'PROTOCOL.json')['input_bindings'];bindings=dict(inherited)
 runtime_imports=read(N/'RUNTIME_IMPORT_BINDINGS.json')
 assert all(sha(f)==h for f,h in runtime_imports.items()),'IMPORTED_IMPLEMENTATION_DRIFT'
 bindings.update(runtime_imports)
 files += [N/x for x in ('SOURCES.json','COHORT.json','INITIAL_SELECTION.json','AUTHORIZATION.json','HISTORY_BINDINGS.json','INITIAL_REUSE.json','PERCEPTION_COMPLETE.json','OFFICIAL_PROTOCOL.json','STATIC_PREFLIGHT.json','OFFLINE_CONTRACT_TESTS.json','UPSTREAM_ASSET_AUDIT.json','PREPARATION_FIXES.json','PRE_FREEZE_CODE_REVIEW.json','ARITHMETIC_CONTRACT_TESTS.json','perception.log','perception-v2.log','SOURCE_VIEWPORT_AUDIT.json','PERCEPTION_EQUIVALENCE.json','DINO_LOAD.json','RUNTIME_IMPORT_BINDINGS.json')]
 files += [CANVAS/x for x in ('ADAPTER_PREFLIGHT.json','variable-canvas-observer-BUILD.json','builds/variable-canvas-observer/app.apk')]
 files += [*list((ROOT/'research/mobile_flutter_canvas_v2').glob('*.py')),ROOT/'research/mobile_flutter_canvas_v2/harness.dart']
 files += [ROOT/'.local/evaluation-vision-ocr-v1',ROOT/'research/mobile_feedback_v4/repair.py',ROOT/'research/mobile_declarui_flutter20_v1/prompts.py',ROOT/'research/mobile_declarui_flutter20_v1/run.py',ROOT/'research/mobile_declarui20_v1/prompts.py']
 for folder in (N/'perception',):files+=list(folder.rglob('*'))
 for p,entry in read(SOURCES).items():
  for key in ('source','native_content','reference'):
   path=Path(entry['receipt'][key]);assert sha(path)==entry['receipt'][key+'_sha256'];files.append(path)
  files+=list((N/'pages'/p/'initial').rglob('*')) if (N/'pages'/p/'initial').exists() else []
 for name in ('Flutter_Split2TypePrompt.txt',):files.append(UP/'Scripts/data_preprocess/component_extraction/component_analysis/prompt_repo'/name)
 files += [UP/'Scripts/code_generation/utils/prompt_templates/Flutter/FirstPrompt.txt',UP/'Scripts/code_generation/utils/prompt_templates/RefineCompileErrorPrompt.txt',ROOT/'outputs/mobile-declarui20-v1-20261119/UPSTREAM_FREEZE.json',ROOT/'outputs/mobile-declarui20-v1-20261119/WEIGHTS.json']
 files += [DATA/'metrics/RESULTS.json',DATA/'CLOSURE.json']
 historical=read(DATA/'metrics/RESULTS.json')['rows']
 for row in historical:
  if row['page'] in PAGES and row['arm']=='full' and row['status']=='success':
   files += [Path(row['render_folder'])/name for name in ('unified-dsl.json','shallow.json','local.json','COMPILE_PROOF.json')]
 for f in files:
  if f.is_file():bindings[str(f.resolve())]=sha(f)
 logical=count+60*4+60*2+57
 protocol=dict(run_root=str(N),models=[MODEL],pages=PAGES,models_compared_within_each=True,primary_arms=['flutter_feedback','declarui','direct'],auxiliary_arms=['no_visual_feedback','rn_transfer'],
  planned_primary_rows=180,planned_total_rows=300,max_concurrency=2,logical_cap=logical,physical_cap=logical*3,
  length_ladders=LADDERS,official_protocol=str(N/'OFFICIAL_PROTOCOL.json'),input_bindings=bindings,
  time_window=dict(start=START.isoformat(),end=END.isoformat(),headroom='stream deadline+240sec per physical dispatch'),
  call_plan=dict(feedback_max=57,direct_initial=60,direct_compiler_repair_max=60,declarui_descriptions=count,declarui_initial=60,declarui_compiler_repairs_max=180),
  scheduling='One native-feedback API worker plus one baseline API worker; second baseline slot opens only after FEEDBACK_COMPLETE. Max2 global in-flight throughout; one native renderer.',
  method='Frozen v17 and validated native Flutter feedback20; source-derived variable canvas only, constraints and prompts unchanged except canvas dimensions and page/stage routing.',
  upstream_policy='Exact historical initial DSL reused for57;120/151/196 retained as failed upstream cells, scores null. No score-based filtering/replacement/reroll.',
  baseline_policy='Fresh Direct screenshot-only and original DeclarUI perception/typing/generation, same source viewport and native renderer. Preserve static nonconformance flags and scorable outputs just as frozen20; no visual score repair.',
  retry_policy='Existing bounded official client; SDK0; no score-based retry; outputs length ladder with per-dispatch cutoff; credentials/balance/policy errors stop task.',
  metrics='Original14, noCLIP; full60 each arm, per-source strata, own/paired valid n; immutable historical results. No equal-cost/exact-weight-snapshot/independent-holdout claim.',
  source_strata={'extension65':30,'legacy143':30},sixty_conditional_gate=str(PILOT/'STABILITY_GATE.json'),created=now())
 save(N/'PROTOCOL.json',protocol)
 save(N/'ACTIVE_HANDOFF.json',dict(status='prepared',pages=60,protocol=str(N/'PROTOCOL.json'),deadline=END.isoformat(),updated=now()))
 print('frozen60',count,'description calls',logical,'logical cap',logical*3,'physical cap',flush=True)
if __name__=='__main__':
 import sys
 {'initials':initials,'freeze':freeze}[sys.argv[1]]()
