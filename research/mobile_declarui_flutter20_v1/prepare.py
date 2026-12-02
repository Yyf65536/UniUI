"""Prepare offline, smoke-test native capture, then freeze before model calls."""
from .common import *
from .client import START,END
from html_generation_v5.length_policy_v2 import LADDERS
import shutil,subprocess

def setup():
 assert not (N/'PROTOCOL.json').exists(),'ALREADY_FROZEN'
 N.mkdir(parents=True,exist_ok=True)
 save(N/'AUTHORIZATION.json',dict(scope='Continue DeclarUI external comparator; fixed existing20, same nominal DeepSeek model, Flutter Android; retain originals; qualify before60.',
  user_request='Continue DeclarUI comparator work',prior_authorization='Restore/run20 same-model comparison; discussion established adding original Flutter branch.',
  no_sixty_dispatch=True,window_start=START.isoformat(),window_end=END.isoformat(),max_workers=2))
 save(N/'SOURCES.json',read(FLUTTER_PRIOR/'SOURCES.json'))
 history=FLUTTER_PRIOR/'metrics/RESULTS.json';rows=read(history)['rows'];assert len(rows)==60
 save(N/'HISTORICAL_ROWS.json',dict(source=str(history),sha256=sha(history),rows=rows))
 # New package ID and capture port; original visual shell and package lock retained.
 for path in (H/'android').rglob('*'):
  if path.is_file() and path.suffix in ('.kt','.kts','.xml') and 'build' not in path.parts and '.gradle' not in path.parts:
   text=path.read_text();changed=text.replace('org.uniui.research.mobile_flutter20','org.uniui.research.declarui_flutter20')
   if changed!=text:path.write_text(changed)
 (H/'lib/cases').mkdir(exist_ok=True)
 # Remove copied generated cases from the NEW harness only; original results are read-only.
 for path in (H/'lib/cases').glob('*.dart'):path.unlink()
 source=FLUTTER_PRIOR/'pages/1/direct/initial/GeneratedScreen.dart'
 dest=N/'preflight';dest.mkdir(exist_ok=True);shutil.copyfile(source,dest/'GeneratedScreen.dart')
 save(N/'PERCEPTION_REUSE.json',dict(source=str(PRIOR/'perception'),source_manifest=str(PRIOR/'PERCEPTION_COMPLETE.json'),
  source_manifest_sha256=sha(PRIOR/'PERCEPTION_COMPLETE.json'),reuse='Detector crops/boxes/masks only; fresh Flutter widget descriptions, no RN descriptions or UniUI DSL supplied to model.',
  pages=PAGES))
 print('Offline setup ready',flush=True)

def freeze():
 assert not (N/'PROTOCOL.json').exists(),'ALREADY_FROZEN'
 assert read(N/'PREFLIGHT.json')['passed']
 assert read(N/'HISTORY_PREFLIGHT.json')['passed']
 official=dict(endpoint='https://api.deepseek.com/responses',wire_model='deepseek-flash',expected_response_model='deepseek-flash',credential_file='$HOME/.config/deepseek/official.env',exact_snapshot_not_proven=True)
 save(N/'OFFICIAL_PROTOCOL.json',official)
 files=[N/x for x in ['AUTHORIZATION.json','SOURCES.json','HISTORICAL_ROWS.json','PERCEPTION_REUSE.json','PREFLIGHT.json','HISTORY_PREFLIGHT.json','OFFICIAL_PROTOCOL.json']]
 files+=[PRIOR/x for x in ['PROTOCOL.json','RECOVERY_v2.json','CLOSURE.json','UPSTREAM_FREEZE.json','WEIGHTS.json','PERCEPTION_COMPLETE.json']]
 files+=[FLUTTER_PRIOR/x for x in ['PROTOCOL.json','CLOSURE.json','SOURCES.json','metrics/RESULTS.json']]
 sources=read(N/'SOURCES.json');count=0
 for page in PAGES:
  entry=sources[page];assert entry['preflight']['canvas']==[375,642]
  for key in ('reference','native_content','source'):
   path=Path(entry['receipt'][key]);assert sha(path)==entry['receipt'][key+'_sha256'];files.append(path)
  receipt=PRIOR/'perception'/page/'RESULT.json';files.append(receipt);crops=read(receipt)['crops']
  count+=max(1,(len(crops)+8)//9);files.extend(Path(c['path']) for c in crops)
 for row in read(N/'HISTORICAL_ROWS.json')['rows']:
  if row['render_folder']:
   files.extend(Path(row['render_folder'])/'render'/x for x in ['GeneratedScreen.png','GeneratedScreen.json'])
 files+=list(Path(__file__).parent.glob('*.py'))+[Path(__file__).with_name('harness.dart')]
 for dirname in ['mobile_flutter20_v1','mobile_responses_v5','mobile_declarui20_v1','html_generation_v5','html484_deepseek_v1','html50_deepseek_v1','viewport_v8']:
  files+=list((ROOT/'research'/dirname).glob('*.py'))
 files+=[ROOT/'research/mobile_paper20_v1/prompts.py',ROOT/'research/viewport_v4/common.py',ROOT/'research/viewport_v3_live/client.py',ROOT/'research/mobile_flutter20_v1/harness.dart']
 files+=[UP/'Scripts/data_preprocess/component_extraction/component_analysis/prompt_repo/Flutter_Split2TypePrompt.txt',UP/'Scripts/code_generation/utils/prompt_templates/Flutter/FirstPrompt.txt',UP/'Scripts/code_generation/utils/prompt_templates/RefineCompileErrorPrompt.txt']
 files+=[H/x for x in ['pubspec.yaml','pubspec.lock','.dart_tool/package_config.json','android/app/build.gradle.kts','android/gradle.properties','lib/main.dart']]
 adaptations=[
  'Author Flutter widget typing and Flutter FirstPrompt, original DINO SwinB/SAM ViT-H crops reused unchanged; fresh model-generated Flutter descriptions.',
  'Single-page PTG with one node and zero edges; no invented cross-page navigation.',
  'Same nominal DeepSeek v4.1-flash official Responses API, actual alias deepseek-flash; exact server snapshot not proven.',
  'Same frozen source crop, canonical375x642, original Flutter3.47.2/Dart3.13.2 Android API35 harness; package ID and local capture port isolated; rendering semantics unchanged.',
  'Same CODE_INSTRUCTION and static validator as historical Flutter Direct, including callback/resource/content constraints; author placeholder asset replaced with neutral footprints/built-in icons.',
  'At most three compiler/schema/executable-interface repairs; first executable/analyzable code selected. Visual nonconformance remains scored and flagged, never silently repaired or filtered. No visual feedback or metric selection.',
  'Historical UniUI full is RN-refined DSL transferred to Flutter, not Flutter-native feedback. Keep pre-feedback transfer and Direct as separate arms.',
  'Development20; no held-out, equal-cost or exact provider-snapshot claim; originals read-only; no60dispatch.'
 ]
 protocol=dict(run_root=str(N),models=[MODEL],pages=PAGES,arms=['declarui'],max_concurrency=2,
  logical_cap=count+80,physical_cap=3*(count+80),length_ladders=LADDERS,official_protocol=str(N/'OFFICIAL_PROTOCOL.json'),
  input_bindings={str(p):sha(p) for p in sorted(set(files))},canvas=[375,642],
  time_window=dict(start=START.isoformat(),end=END.isoformat(),headroom='stream deadline +240seconds'),
  adaptations=adaptations,model_call_plan=dict(component_description_batches=count,initial_generation=20,compiler_repairs_max=60),
  selection='Fixed all20, no outcome selection',history_read_only=True,sixty_page_dispatch=False)
 save(N/'PROTOCOL.json',protocol)
 (N/'ADAPTATION.md').write_text('# DeclarUI Flutter20 adaptation\n\n'+'\n'.join('- '+x for x in adaptations)+'\n')
 save(N/'ACTIVE_HANDOFF.json',dict(status='prepared',protocol=str(N/'PROTOCOL.json'),original_results_read_only=True))
 print('Frozen:',count,'description requests +20initial + <=60compiler repairs;',len(set(files)),'bindings',flush=True)

if __name__=='__main__':
 import sys
 {'setup':setup,'freeze':freeze}[sys.argv[1]]()
