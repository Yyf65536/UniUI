from .common import *
import shutil,subprocess

def main():
 assert read(PILOT/'STABILITY_GATE.json')['qualified_for_fixed60_extension'] and read(PILOT/'INDEPENDENT_AUDIT.json')['passed']
 assert read(CANVAS/'ADAPTER_PREFLIGHT.json')['passed']
 assert not N.exists();N.mkdir()
 sources=read(DATA/'SOURCES.json');save(SOURCES,{p:sources[p] for p in PAGES})
 save(N/'COHORT.json',read(DESIGN/'CANDIDATE60.json'))
 save(N/'INITIAL_SELECTION.json',read(DESIGN/'FLUTTER60_READINESS_20261121.json'))
 save(N/'AUTHORIZATION.json',dict(request='User authorized fixed60 expansion after stable native Flutter20; same-model UniUI/DeclarUI/Direct, preserve originals, constraints fixed, paid dispatch only18:00-09:00.',
  qualification=str(PILOT/'STABILITY_GATE.json'),qualification_sha256=sha(PILOT/'STABILITY_GATE.json'),pages=PAGES,model=MODEL,
  primary_rows=180,auxiliary_rows=120,upstream_missing_initial=['120','151','196'],missing_policy='Retain upstream failures and null scores in full60 denominator, no replacement/reroll.',
  input_generation_reused=True,grouping='Historical model-specific functional grouping and initial DSL retained; no RN-refined DSL used to initialize Flutter feedback.',
  endpoint='https://api.deepseek.com/responses',window_start='2026-11-20T18:00:00+08:00',window_end='2026-11-21T09:00:00+08:00',max_api_concurrency=2,created=now()))
 bindings={}
 for parent in (PILOT,ROOT/'outputs/mobile-declarui-flutter20-v1-20261120',ROOT/'outputs/mobile-flutter20-v1-20261118'):
  for f,h in read(parent/'CLOSURE.json')['files'].items():assert sha(f)==h;bindings[f]=h
  bindings[str(parent/'CLOSURE.json')]=sha(parent/'CLOSURE.json')
 save(N/'HISTORY_BINDINGS.json',bindings)
 for p,e in read(SOURCES).items():
  for k in ('source','native_content','reference'):assert sha(e['receipt'][k])==e['receipt'][k+'_sha256']
  assert e['receipt']['canvas'] in ([375,642],[375,650],[375,797])
 # Copy new harness only, leaving all frozen earlier app sources and build receipts untouched.
 subprocess.run(['cp','-cR',str(PILOT/'harness'),str(H)],check=True)
 for f in (H/'lib').rglob('*.dart'):f.unlink()
 (H/'lib/cases').mkdir(exist_ok=True)
 for f in (H/'android').rglob('*'):
  if f.is_file() and f.suffix in ('.kt','.kts','.xml') and 'build' not in f.parts and '.gradle' not in f.parts:
   a=f.read_text();b=a.replace('org.uniui.research.flutter_feedback20','org.uniui.research.flutter60')
   if a!=b:f.write_text(b)
 save(N/'ACTIVE_HANDOFF.json',dict(status='offline_perception_preparation',pages=60,paid_calls=0,updated=now()))
 print('fixed60 setup',len(bindings),'historical bindings',flush=True)
if __name__=='__main__':main()
