"""Frozen14 metrics on all available DeclarUI pages; exact historical RN values retained."""
from .common import *
from mobile_flutter20_v1.report import METRICS,LOWER,finite
from viewport_v8.measure_available_v3 import run as score
from collections import Counter
import statistics,math
ARMS=('full','declarui','no_visual_feedback','image_only')
def main():
 from .ocr_runtime import install
 install()
 protocol=read(N/'PROTOCOL.json')
 for p,h in protocol['input_bindings'].items():assert sha(p)==h,p
 generated=read(N/'GENERATION_COMPLETE.json')['rows'];assert len(generated)==60
 assert {r['page'] for r in generated}==set(PAGES)
 manifest=dict(rows=generated,sources=str(N/'SOURCES.json'),backend='ReactNativeExpoWeb',historical_results_unchanged=True)
 if not (N/'METRIC_MANIFEST.json').exists():save(N/'METRIC_MANIFEST.json',manifest)
 else:assert read(N/'METRIC_MANIFEST.json')==manifest
 if not (N/'metrics').exists():score(str(N/'METRIC_MANIFEST.json'),str(N/'metrics'))
 measured=read(N/'metrics/RESULTS.json')['rows'];historical=read(N/'HISTORICAL_ROWS.json')['rows']
 rows=measured+historical;assert len(rows)==240
 assert len({(r['arm'],r['page']) for r in rows})==240
 index={(r['arm'],r['page']):r for r in rows};summaries={};paired={}
 for arm in ARMS:
  selected=[index[arm,p] for p in PAGES];good=[r for r in selected if r['status']=='success']
  for r in selected:
   if r['status']=='success':assert set(r['metrics'])==set(METRICS)
   else:assert r['metrics'] is None
  means={}
  for metric in METRICS:
   vals=[r['metrics'][metric] for r in good if finite(r['metrics'][metric])]
   means[metric]=dict(n=len(vals),mean=statistics.fmean(vals) if vals else None)
   if vals:assert abs(means[metric]['mean']-math.fsum(vals)/len(vals))<1e-10
  summaries[arm]=dict(success=len(good),denominator=60,success_rate=len(good)/60,
    first_generation_success=sum(r.get('first_generation_success') is True for r in selected),
    first_generation_known=sum(type(r.get('first_generation_success')) is bool for r in selected),
    first_generation_definition='Initial code render success' if arm=='declarui' else 'Historical arm-specific generation flag; not assumed identical to initial code render',
    status=dict(Counter(r['status'] for r in selected)),means=means)
 for other in ARMS[1:]:
  result={}
  for metric in METRICS:
   pairs=[(p,index['full',p]['metrics'][metric],index[other,p]['metrics'][metric]) for p in PAGES
    if index['full',p]['status']==index[other,p]['status']=='success'
    and finite(index['full',p]['metrics'][metric]) and finite(index[other,p]['metrics'][metric])]
   sign=-1 if metric in LOWER else 1
   result[metric]=dict(n=len(pairs),pages=[p for p,a,b in pairs],
    ours=statistics.fmean(a for p,a,b in pairs) if pairs else None,
    comparator=statistics.fmean(b for p,a,b in pairs) if pairs else None,
    delta=statistics.fmean(a-b for p,a,b in pairs) if pairs else None,
    ours_better=sum(sign*(a-b)>1e-10 for p,a,b in pairs),ours_worse=sum(sign*(a-b)<-1e-10 for p,a,b in pairs),
    tied=sum(abs(a-b)<=1e-10 for p,a,b in pairs))
  paired[other]=result
 events=[json.loads(s) for s in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()]
 started=[e for e in events if e['event']=='started'];closed=[e for e in events if e['event'] in ('completed','failed')]
 assert len(started)==len(closed) and Counter(e['request_id'] for e in started)==Counter(e['request_id'] for e in closed)
 assert all(n==1 for n in Counter(e['request_id'] for e in started).values())
 assert len(started)<=protocol['physical_cap']
 assert all(e.get('response_model')=='deepseek-flash' for e in closed if e['event']=='completed')
 for r in measured:
  if r['status']=='success':
   folder=Path(r['render_folder']);capture=read(folder/'render/GeneratedScreen.json')
   assert capture['typechecked'] and not capture['pageErrors']
   assert sha(folder/'render/GeneratedScreen.png')==r['image_sha256']
 for p,h in protocol['input_bindings'].items():assert sha(p)==h,p
 summary=dict(model=MODEL,wire_model='deepseek-flash',backend='ReactNativeExpoWeb',pages=PAGES,
  summaries=summaries,paired=paired,requests=dict(started=len(started),closed=len(closed),inflight=0,
   outcomes=dict(Counter(e.get('outcome') for e in closed)),usage_total_tokens=sum((e.get('usage') or {}).get('total_tokens',0) for e in closed)),
  interpretation='DeclarUI single-page adaptation; historical same nominal model UniUI and Direct reused; exact server snapshot not established; fixed60 source-stratified cohort, no held-out or native-RN claim; no mixed-model/composite score.',
  audit=dict(passed=True,rows=240,metrics=14,history_bindings_verified=True,means_independently_recomputed=True,ledger_closed=True),
  adaptations=protocol['adaptations'])
 primary_common={}
 for m in METRICS:
  pages=[p for p in PAGES if all(index[a,p]['status']=='success' and finite(index[a,p]['metrics'][m]) for a in ('full','declarui','image_only'))]
  primary_common[m]=dict(n=len(pages),pages=pages,means={a:statistics.fmean(index[a,p]['metrics'][m] for p in pages) if pages else None for a in ('full','declarui','image_only')})
 summary['primary_common']=primary_common
 save(N/'SUMMARY.json',summary);save(N/'COMPARISON_ROWS.json',dict(rows=rows))
 fmt=lambda v:f'{v:.6f}' if finite(v) else 'null'
 lines=['# DeclarUI60 same-model RN comparison','',summary['interpretation'],'',
  '|Arm|Final render success|First-generation flag (known n)|','|---|---:|---:|']
 for a in ARMS:
  v=summaries[a];lines.append(f'|{a}|{v["success"]}/60|{v["first_generation_success"]} ({v["first_generation_known"]})|')
 lines+=['','Historical first-generation flags have their original definitions; DeclarUI first-pass is initial code compile/render, before compiler corrections.','',
  '|Metric|'+'|'.join(a+' mean (n)' for a in ARMS)+'|','|---|'+'---:|'*len(ARMS)]
 for m in METRICS:lines.append('|'+m+'|'+'|'.join(f'{fmt(summaries[a]["means"][m]["mean"])} ({summaries[a]["means"][m]["n"]})' for a in ARMS)+'|')
 lines+=['','## UniUI minus DeclarUI on paired successes','',
  '|Metric|n|UniUI|DeclarUI|Delta|UniUI better/worse/tied|','|---|---:|---:|---:|---:|---:|']
 for m,v in paired['declarui'].items():lines.append(f'|{m}|{v["n"]}|{fmt(v["ours"])}|{fmt(v["comparator"])}|{fmt(v["delta"])}|{v["ours_better"]}/{v["ours_worse"]}/{v["tied"]}|')
 lines+=['','## Requests and preservation','',json.dumps(summary['requests']),'',
  '240 rows complete; failures null; all14metrics retained; historical protocols, code, renders and scores unchanged. Geometry/conformance is separate from render availability.','',
  '## Adaptations','']+['- '+x for x in protocol['adaptations']]
 lines+=['','## Three-primary-arm common-success means','','|Metric|n|UniUI|DeclarUI|Direct|','|---|---:|---:|---:|---:|']
 for m,v in primary_common.items():lines.append('|'+m+'|'+str(v['n'])+'|'+'|'.join(fmt(v['means'][a]) for a in ('full','declarui','image_only'))+'|')
 (N/'SUMMARY.md').write_text('\n'.join(lines)+'\n')
 lines=['# All240 fixed-page rows','', '|Page|Arm|Status|'+'|'.join(METRICS)+'|','|---|---|---|'+'---:|'*14]
 for p in PAGES:
  for a in ARMS:
   row=index[a,p];lines.append('|'+p+'|'+a+'|'+row['status']+'|'+'|'.join(fmt((row.get('metrics') or {}).get(m)) for m in METRICS)+'|')
 (N/'FULL_TABLE.md').write_text('\n'.join(lines)+'\n')
 save(N/'AUDIT.json',summary['audit'])
 save(N/'ACTIVE_HANDOFF.json',dict(status='complete',summary=str(N/'SUMMARY.md'),original_results_read_only=True,sixty_page_dispatch=True))
 print(json.dumps({a:dict(success=summaries[a]['success'],ssim=summaries[a]['means']['ssim_rgb_fullframe_v1'],lpips=summaries[a]['means']['lpips_alex_v01']) for a in ARMS},indent=2))
if __name__=='__main__':main()
