"""Independent fixed60 row, arithmetic, ledger and provenance checks."""
from .common import *
from .client import START,END
from mobile_flutter20_v1.report import METRICS,LOWER,finite
from collections import Counter
from datetime import datetime,timezone
import math

def mean(v):return math.fsum(v)/len(v) if v else None
def equal(a,b):assert a==b or a is not None and b is not None and math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12),(a,b)
def main():
 assert not (N/'INDEPENDENT_AUDIT.json').exists()
 protocol=read(N/'PROTOCOL.json')
 for f,h in protocol['input_bindings'].items():assert sha(f)==h,'FROZEN_INPUT_DRIFT:'+f
 rows=read(N/'COMPARISON_ROWS.json')['rows'];s=read(N/'SUMMARY.json');ix={(r['page'],r['arm']):r for r in rows};arms=('full','declarui','no_visual_feedback','image_only')
 assert len(rows)==len(ix)==240 and set(ix)=={(p,a) for p in PAGES for a in arms}
 for r in read(N/'HISTORICAL_ROWS.json')['rows']:assert ix[r['page'],r['arm']]==r,'HISTORY_ROW_CHANGED'
 for a in arms:
  picked=[ix[p,a] for p in PAGES];v=s['summaries'][a];assert v['denominator']==60 and v['status']==dict(Counter(r['status'] for r in picked))
  assert v['success']==sum(r['status']=='success' for r in picked)
  for r in picked:
   if r['status']=='success':assert set(r['metrics'])==set(METRICS)
   else:assert r['metrics'] is None and r['status']=='failed'
  for m in METRICS:
   xs=[r['metrics'][m] for r in picked if r['status']=='success' and finite(r['metrics'][m])];assert v['means'][m]['n']==len(xs);equal(v['means'][m]['mean'],mean(xs))
 for other,mm in s['paired'].items():
  for m,v in mm.items():
   ps=[p for p in PAGES if all(ix[p,a]['status']=='success' and finite(ix[p,a]['metrics'][m]) for a in ('full',other))]
   assert ps==v['pages'] and len(ps)==v['n'];xs=[ix[p,'full']['metrics'][m] for p in ps];ys=[ix[p,other]['metrics'][m] for p in ps]
   equal(v['ours'],mean(xs));equal(v['comparator'],mean(ys));equal(v['delta'],mean([x-y for x,y in zip(xs,ys)]))
   ds=[(x-y)*(-1 if m in LOWER else 1) for x,y in zip(xs,ys)]
   assert v['ours_better']==sum(d>1e-10 for d in ds) and v['ours_worse']==sum(d< -1e-10 for d in ds) and v['tied']==sum(abs(d)<=1e-10 for d in ds)
 for m,v in s['primary_common'].items():
  ps=[p for p in PAGES if all(ix[p,a]['status']=='success' and finite(ix[p,a]['metrics'][m]) for a in ('full','declarui','image_only'))];assert ps==v['pages'] and len(ps)==v['n']
  for a,value in v['means'].items():equal(value,mean([ix[p,a]['metrics'][m] for p in ps]))
 sources=read(N/'SOURCES.json')
 for p in PAGES:
  r=ix[p,'declarui']
  if r['status']=='success':
   folder=Path(r['render_folder']);capture=read(folder/'render/GeneratedScreen.json');assert capture['typechecked'] and not capture['pageErrors']
   assert sha(folder/'render/GeneratedScreen.png')==r['image_sha256']
   from PIL import Image
   assert list(Image.open(folder/'render/GeneratedScreen.png').size)==sources[p]['receipt']['canvas']
   assert [b['image_sha256'] for b in r['ocr_bindings']]==[sources[p]['receipt']['reference_sha256'],r['image_sha256']]
  result=read(N/'pages'/p/'RESULT.json');assert result['compiler_corrections']<=3
  assert result['first_generation_success']==(result['status']=='success' and result['compiler_corrections']==0)
 events=[json.loads(t) for t in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()];live=set();started=set();peak=0
 for e in events:
  assert START<=datetime.fromisoformat(e['timestamp_utc'])<END,'OUTSIDE_PAID_WINDOW'
  if e['event']=='started':
   assert e['request_id'] not in started;started.add(e['request_id']);live.add(e['request_id']);peak=max(peak,len(live))
  elif e['event'] in ('completed','failed'):
   assert e['request_id'] in live;live.remove(e['request_id'])
   if e['event']=='completed':assert e['response_model']=='deepseek-flash'
 assert not live and peak<=2 and len(started)<=protocol['physical_cap']
 audit=dict(passed=True,rows=240,pages=60,metrics=14,full_denominators=True,historical_rows_exactly_preserved=180,arithmetic_common_and_paired=True,requests=dict(Counter(e['event'] for e in events)),inflight=0,peak=peak,all_requests_within_window=True,inputs_verified=len(protocol['input_bindings']),created=datetime.now(timezone.utc).isoformat())
 save(N/'INDEPENDENT_AUDIT.json',audit)
 paper=Path('$STUDY_ROOT/ui2code paper/审稿修改/MOBILE_DECLARUI_RN60_HANDOFF_20261124.json')
 handoff=dict(status='complete_audited',summary=str(N/'SUMMARY.md'),full_table=str(N/'FULL_TABLE.md'),audit=str(N/'INDEPENDENT_AUDIT.json'),primary_common=s['primary_common'],remaining='Separate v22 source-adapter regeneration of3 historical failures and Flutter baseline capture diagnosis remain pending. No full228 DeclarUI authorization.',original_results_preserved=True)
 assert not paper.exists();save(paper,handoff)
 files=[f for f in N.rglob('*') if f.is_file() and not f.is_symlink() and not any(x in f.parts for x in ['workers','ocr-runtime']) and f.name not in ('CLOSURE.json','ACTIVE_HANDOFF.json') and not f.name.endswith(('.lock','.log','.tmp'))]
 files+=list(Path(__file__).parent.glob('*.py'))+[paper]
 save(N/'CLOSURE.json',dict(status='complete_audited',created=audit['created'],files={str(f):sha(f) for f in files},exclusions=['mutable worker projects','local OCR cache','runtime logs/locks','ACTIVE_HANDOFF']))
 save(N/'ACTIVE_HANDOFF.json',dict(handoff,paper_handoff=str(paper)));print(json.dumps(audit),flush=True)
if __name__=='__main__':main()
