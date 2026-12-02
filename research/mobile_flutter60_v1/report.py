"""Frozen fourteen metrics, full denominators, within-model common and stratified arithmetic."""
from .common import *
from .render import ARMS
from mobile_flutter20_v1.report import METRICS,LOWER
from mobile_flutter_feedback20_v1.report import finite
from collections import Counter
import statistics

def mean(xs):return statistics.fmean(xs) if xs else None
def summary(rows,pages):
 ix={(r['page'],r['arm']):r for r in rows};out={'arms':{},'paired':{},'primary_common':{}}
 for arm in ARMS:
  rs=[ix[p,arm] for p in pages];item=dict(denominator=len(pages),status_counts=dict(Counter(r['status'] for r in rs)),metrics={})
  for m in METRICS:
   ps=[p for p in pages if ix[p,arm]['status']=='success' and finite((ix[p,arm].get('metrics') or {}).get(m))]
   item['metrics'][m]=dict(n=len(ps),pages=ps,mean=mean([ix[p,arm]['metrics'][m] for p in ps]))
  out['arms'][arm]=item
 for m in METRICS:
  ps=[p for p in pages if all(ix[p,a]['status']=='success' and finite((ix[p,a].get('metrics') or {}).get(m)) for a in ARMS[:3])]
  out['primary_common'][m]=dict(n=len(ps),pages=ps,means={a:mean([ix[p,a]['metrics'][m] for p in ps]) for a in ARMS[:3]})
 for arm in ARMS[1:]:
  out['paired'][arm]={}
  for m in METRICS:
   ps=[p for p in pages if all(ix[p,a]['status']=='success' and finite((ix[p,a].get('metrics') or {}).get(m)) for a in ('flutter_feedback',arm))]
   ds={p:ix[p,'flutter_feedback']['metrics'][m]-ix[p,arm]['metrics'][m] for p in ps};bs={p:(-d if m in LOWER else d) for p,d in ds.items()}
   out['paired'][arm][m]=dict(n=len(ps),pages=ps,feedback_mean=mean([ix[p,'flutter_feedback']['metrics'][m] for p in ps]),comparator_mean=mean([ix[p,arm]['metrics'][m] for p in ps]),
    delta=mean(list(ds.values())),page_deltas=ds,better=[p for p,d in bs.items() if d>1e-9],equal=[p for p,d in bs.items() if abs(d)<=1e-9],worse=[p for p,d in bs.items() if d< -1e-9])
 return out

def main():
 assert not (N/'metrics').exists();assert read(N/'FINAL_STATIC_VALIDATION.json')['passed']
 rows=read(N/'RENDER_ROWS.json');assert len(rows)==300
 save(N/'METRIC_MANIFEST.json',dict(sources=str(SOURCES),rows=rows,backend='FlutterAndroid'))
 from paper_pipeline_v1_1.metrics import run
 rows=run(N/'METRIC_MANIFEST.json',N/'metrics')['rows'];save(N/'COMPARISON_ROWS.json',rows)
 result=summary(rows,PAGES);cohort=read(N/'COHORT.json')['rows']
 result.update(rows=300,model=MODEL,strata={s:summary(rows,[r['page'] for r in cohort if r['origin']==s]) for s in ('extension65','legacy143')},
  interpretation='Native Flutter feedback initialized from saved pre-feedback DSL. RN-refined transfer separate. Same nominal provider alias, no immutable snapshot/equal-cost/end-to-end fresh generation/held-out claim.',
  missing_initial_pages=['120','151','196'],constraints_unchanged=True,created=now())
 execution={}
 for a in ARMS:
  rs=[r for r in rows if r['arm']==a]
  execution[a]=dict(denominator=60,render_success=sum(r['status']=='success' for r in rs),common_viewport_pass=sum(r.get('geometry_pass') is True for r in rs),
   strict_geometry_pass=sum(r.get('strict_geometry_pass') is True for r in rs) if a not in ('direct','declarui') else None,
   first_code_available=sum(r.get('first_code_available') is True for r in rs) if a in ('direct','declarui') else None,
   compiler_corrections=sum(r.get('compiler_corrections',0) for r in rs) if a in ('direct','declarui') else None,
   static_constraint_pass=sum(r.get('constraint_pass') is True for r in rs) if a in ('direct','declarui') else None,
   first_generation_scope='Fresh Dart generation for baselines only; historical initial DSL reused in feedback/transfer arms')
 result['execution']=execution
 save(N/'SUMMARY.json',result)
 fmt=lambda x:f'{x:.6f}' if finite(x) else 'null'
 lines=['# Flutter60 same-model comparison','',result['interpretation'],'','| Arm | Successful renders /60 | SSIM RGB | LPIPS ↓ | Text box IoU | Center distance ↓ |','|---|---:|---:|---:|---:|---:|']
 key=['ssim_rgb_fullframe_v1','lpips_alex_v01','text_box_iou_coverage','matched_center_distance_diagonal']
 for a,v in result['arms'].items():lines.append('| '+a+' | '+str(v['status_counts'].get('success',0))+'/60 | '+' | '.join(fmt(v['metrics'][m]['mean'])+' (n='+str(v['metrics'][m]['n'])+')' for m in key)+' |')
 lines+=['','## Common successful pages across three primary arms','','| Metric | n | Flutter feedback | DeclarUI | Direct |','|---|---:|---:|---:|---:|']
 for m,v in result['primary_common'].items():lines.append('| '+m+' | '+str(v['n'])+' | '+' | '.join(fmt(v['means'][a]) for a in ARMS[:3])+' |')
 lines+=['','## All14 own-success means','','| Metric | '+' | '.join(ARMS)+' |','|---|'+'---:|'*5]
 for m in METRICS:lines.append('| '+m+' | '+' | '.join(fmt(result['arms'][a]['metrics'][m]['mean'])+' (n='+str(result['arms'][a]['metrics'][m]['n'])+')' for a in ARMS)+' |')
 lines+=['','## Paired changes','','| Comparator | Metric | n | Feedback − comparator | Better/equal/worse |','|---|---|---:|---:|---:|']
 for a,mm in result['paired'].items():
  for m,v in mm.items():lines.append(f"| {a} | {m} | {v['n']} | {fmt(v['delta'])} | {len(v['better'])}/{len(v['equal'])}/{len(v['worse'])} |")
 lines+=['','## Execution and constraints','','| Arm | Render /60 | Common viewport bounds /60 | First executable Dart /60 | Compiler corrections | Static conformance /60 |','|---|---:|---:|---:|---:|---:|']
 for a,v in execution.items():lines.append('| '+a+' | '+' | '.join(str(v[k]) for k in ('render_success','common_viewport_pass','first_code_available','compiler_corrections','static_constraint_pass'))+' |')
 lines+=['','First-code availability and static conformance are distinct; original nonconforming-but-safe outputs remain scored unchanged. Missing generation is not successful generation.','']
 (N/'SUMMARY.md').write_text('\n'.join(lines)+'\n')
 lines=['# All300 page/arm cells','','| Page | Arm | Status | '+' | '.join(METRICS)+' |','|---|---|---|'+'---:|'*14]
 for r in sorted(rows,key=lambda r:(int(r['page']),r['arm'])):lines.append('| '+r['page']+' | '+r['arm']+' | '+r['status']+' | '+' | '.join(fmt((r.get('metrics') or {}).get(m)) for m in METRICS)+' |')
 (N/'FULL_TABLE.md').write_text('\n'.join(lines)+'\n')
 print(json.dumps({a:v['status_counts'] for a,v in result['arms'].items()}),flush=True)
if __name__=='__main__':main()
