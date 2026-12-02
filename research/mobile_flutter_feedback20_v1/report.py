"""Score new Flutter branch once; reuse all original comparator metric rows."""
from .common import *
import math,statistics
from collections import Counter
from mobile_flutter20_v1.report import METRICS,LOWER

def finite(x):return type(x) in (int,float) and math.isfinite(x)
def summarize(rows):
 arms=['flutter_feedback','declarui','direct','no_visual_feedback','full'];summaries={}
 for arm in arms:
  rs=[r for r in rows if r['arm']==arm];assert len(rs)==20
  summaries[arm]=dict(denominator=20,status_counts=dict(Counter(r['status'] for r in rs)),metrics={})
  for m in METRICS:
   valid=[r for r in rs if r['status']=='success' and finite((r.get('metrics') or {}).get(m))]
   summaries[arm]['metrics'][m]=dict(n=len(valid),mean=statistics.fmean(r['metrics'][m] for r in valid) if valid else None,pages=[r['page'] for r in valid])
 ix={(r['page'],r['arm']):r for r in rows};pairs={}
 for arm in arms[1:]:
  pairs[arm]={}
  for m in METRICS:
   ps=[p for p in PAGES if all(ix[p,a]['status']=='success' and finite((ix[p,a].get('metrics') or {}).get(m)) for a in ('flutter_feedback',arm))]
   delta={p:ix[p,'flutter_feedback']['metrics'][m]-ix[p,arm]['metrics'][m] for p in ps}
   benefit={p:(-d if m in LOWER else d) for p,d in delta.items()}
   pairs[arm][m]=dict(n=len(ps),pages=ps,feedback_mean=statistics.fmean(ix[p,'flutter_feedback']['metrics'][m] for p in ps) if ps else None,
    comparator_mean=statistics.fmean(ix[p,arm]['metrics'][m] for p in ps) if ps else None,
    delta=statistics.fmean(delta.values()) if ps else None,page_deltas=delta,
    better=[p for p,x in benefit.items() if x>1e-9],equal=[p for p,x in benefit.items() if abs(x)<=1e-9],worse=[p for p,x in benefit.items() if x< -1e-9])
 return dict(arms=summaries,paired=pairs)

def main():
 assert not (N/'metrics/RESULTS.json').exists(),'NO_RESCORE_OR_OVERWRITE'
 assert read(N/'FINAL_STATIC_VALIDATION.json')['passed']
 rows=[]
 for p in PAGES:
  f=N/'pages'/p/'RESULT.json'
  rows.append(read(f) if f.exists() else dict(page=p,model=MODEL,arm='flutter_feedback',status='not_run',metrics=None,render_folder=None))
 save(N/'METRIC_MANIFEST.json',dict(sources=str(N/'SOURCES.json'),rows=rows,backend='FlutterAndroid',partial=any(r['status']!='success' for r in rows)))
 from paper_pipeline_v1_1.metrics import run
 result=run(N/'METRIC_MANIFEST.json',N/'metrics')
 historical=read(DECL/'COMPARISON_ROWS.json')
 if isinstance(historical,dict):historical=historical['rows']
 assert len(historical)==80
 allrows=result['rows']+historical
 assert len(allrows)==100 and len({(r['page'],r['arm']) for r in allrows})==100
 save(N/'COMPARISON_ROWS.json',allrows)
 summary=dict(summarize(allrows),rows=100,model=MODEL,backend='FlutterAndroid',historical_metrics_unchanged=True,
  feedback_interpretation='Initial saved DSL -> fresh native Flutter render -> fresh bounded model patch -> native v17 acceptance/refinement; no RN feedback reuse',
  caveat='Exposed development20; saved initial generation/comparators from earlier dates, same nominal alias not immutable snapshot; no equal budget or new end-to-end source-generation claim')
 save(N/'SUMMARY.json',summary)
 fmt=lambda x:f'{x:.6f}' if finite(x) else 'null'
 lines=['# Flutter-native feedback20 comparison','',summary['caveat'],'','`full` = historical RN-refined DSL transferred to Flutter (supplement). `no_visual_feedback` = initial DSL.','',
  '| Metric | Flutter feedback | DeclarUI | Direct | Initial DSL | RN-refined transfer |','|---|---:|---:|---:|---:|---:|']
 for m in METRICS:
  lines.append('| '+m+' | '+' | '.join(fmt(summary['arms'][a]['metrics'][m]['mean'])+' (n='+str(summary['arms'][a]['metrics'][m]['n'])+')' for a in summary['arms'])+' |')
 lines+=['','Each arm retains20 pages. All14 measures reported; geometric nonconformance is not an exclusion rule.','',
 '| Comparator | Metric | Paired n | Delta feedback − comparator | Better / equal / worse |','|---|---|---:|---:|---:|']
 for a,mm in summary['paired'].items():
  for m,v in mm.items():lines.append(f"| {a} | {m} | {v['n']} | {fmt(v['delta'])} | {len(v['better'])}/{len(v['equal'])}/{len(v['worse'])} |")
 (N/'SUMMARY.md').write_text('\n'.join(lines)+'\n')
 lines=['# All100 fixed page/arm cells','','| Page | Arm | Status | '+' | '.join(METRICS)+' |','|---|---|---|'+'---:|'*len(METRICS)]
 for r in sorted(allrows,key=lambda r:(int(r['page']),r['arm'])):
  lines.append('| '+r['page']+' | '+r['arm']+' | '+r['status']+' | '+' | '.join(fmt((r.get('metrics') or {}).get(m)) for m in METRICS)+' |')
 (N/'FULL_TABLE.md').write_text('\n'.join(lines)+'\n')
 print(json.dumps({a:{m:v['metrics'][m] for m in ['ssim_rgb_fullframe_v1','lpips_alex_v01','text_box_iou_coverage']} for a,v in summary['arms'].items()},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
