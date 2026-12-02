"""Post-generation independent arithmetic/provenance audit; no generation or scoring."""
from .common import *
from mobile_flutter20_v1.report import METRICS,LOWER,finite
from collections import Counter
from datetime import datetime
from statistics import fmean
from PIL import Image

def main():
 protocol=read(N/'PROTOCOL.json');summary=read(N/'SUMMARY.json')
 for p,h in protocol['input_bindings'].items():assert sha(p)==h,p
 for prior in (PRIOR,FLUTTER_PRIOR):
  for p,h in read(prior/'CLOSURE.json')['files'].items():assert sha(p)==h,p
 upstream=read(PRIOR/'UPSTREAM_FREEZE.json')
 for p,h in upstream['files'].items():assert sha(p)==h,p
 for key in ('inputs','weights'):
  for p,h in read(N/'metrics-v2/PROTOCOL.json')[key].items():assert sha(p)==h,p
 rows=read(N/'COMPARISON_ROWS.json')['rows'];arms=['full','declarui','no_visual_feedback','direct']
 assert len(rows)==80 and {(r['arm'],r['page']) for r in rows}=={(a,p) for a in arms for p in PAGES}
 index={(r['arm'],r['page']):r for r in rows}
 assert [r for r in rows if r['arm']!='declarui']==read(N/'HISTORICAL_ROWS.json')['rows']
 for arm in arms:
  selected=[index[arm,p] for p in PAGES];success=[r for r in selected if r['status']=='success']
  assert summary['summaries'][arm]['success']==len(success)
  for row in selected:
   assert row['status'] in ('success','failed')
   assert set(row['metrics'])==set(METRICS) if row['status']=='success' else row['metrics'] is None
  for metric in METRICS:
   values=[r['metrics'][metric] for r in success if finite(r['metrics'][metric])]
   reported=summary['summaries'][arm]['means'][metric];assert reported['n']==len(values)
   assert abs(reported['mean']-fmean(values))<1e-12 if values else reported['mean'] is None
 for comparator in arms[1:]:
  for metric in METRICS:
   pairs=[(p,index['full',p]['metrics'][metric],index[comparator,p]['metrics'][metric]) for p in PAGES
    if index['full',p]['status']==index[comparator,p]['status']=='success'
    and finite(index['full',p]['metrics'][metric]) and finite(index[comparator,p]['metrics'][metric])]
   observed=summary['paired'][comparator][metric];assert observed['pages']==[p for p,a,b in pairs]
   assert observed['n']==len(pairs)
   if pairs:
    assert abs(observed['ours']-fmean(a for p,a,b in pairs))<1e-12
    assert abs(observed['comparator']-fmean(b for p,a,b in pairs))<1e-12
    assert abs(observed['delta']-fmean(a-b for p,a,b in pairs))<1e-12
    direction=-1 if metric in LOWER else 1
    assert observed['ours_better']==sum(direction*(a-b)>1e-10 for p,a,b in pairs)
    assert observed['ours_worse']==sum(direction*(a-b)<-1e-10 for p,a,b in pairs)
 events=[json.loads(x) for x in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()]
 started=[e for e in events if e['event']=='started'];closed=[e for e in events if e['event'] in ('completed','failed')]
 assert Counter(e['request_id'] for e in started)==Counter(e['request_id'] for e in closed)
 assert all(x==1 for x in Counter(e['request_id'] for e in started).values())
 assert len(started)<=protocol['physical_cap']
 assert len({(e['client_folder'],e['logical_call']) for e in started})<=protocol['logical_cap']
 live=set();maximum=0
 for event in events:
  if event['event']=='started':
   live.add(event['request_id']);maximum=max(maximum,len(live))
   at=datetime.fromisoformat(event['timestamp_utc'])
   assert datetime.fromisoformat(protocol['time_window']['start'])<=at<datetime.fromisoformat(protocol['time_window']['end'])
  elif event['event'] in ('completed','failed'):live.remove(event['request_id'])
 assert not live and maximum<=2
 allowed={read(N/'SOURCES.json')[p]['receipt']['reference'] for p in PAGES}
 allowed|={c['path'] for p in PAGES for c in read(PRIOR/'perception'/p/'RESULT.json')['crops']}
 for event in started:
  request=read(event['request_file']);assert request['endpoint']=='https://api.deepseek.com/responses'
  assert request['wire_model']=='deepseek-flash' and request['sdk_retries']==0
  for img in request['images']:assert img['path'] in allowed and sha(img['path'])==img['sha256']
 for event in closed:
  if event['event']=='completed':assert event['response_model']=='deepseek-flash'
 successes=[];counts=Counter();corrections=0;first=0
 for page in PAGES:
  generation=read(N/'pages'/page/'GENERATION.json');corrections+=generation['compiler_corrections']
  assert generation['compiler_corrections']<=3
  first+=generation['first_code_available'];history=generation['history']
  assert generation['first_code_available']==(history[0]['status']=='available')
  for item in history:
   attempt=read(Path(item['folder'])/'ATTEMPT.json')
   if attempt['status']!='available':counts[attempt['status']]+=1
   if attempt.get('source_sha256'):assert sha(Path(item['folder'])/'GeneratedScreen.dart')==attempt['source_sha256']
  if generation['chosen']:assert sha(generation['chosen'])==generation['source_sha256']
  row=index['declarui',page]
  if row['status']=='success':
   folder=Path(row['render_folder']);capture=read(folder/'render/GeneratedScreen.json');shot=folder/'render/GeneratedScreen.png'
   assert capture['typechecked'] and not capture['pageErrors'] and not capture['os_chrome_included']
   assert Image.open(shot).size==(375,642) and sha(shot)==row['image_sha256']
   assert sha(folder/'GeneratedScreen.dart')==generation['source_sha256']
   successes.append(sha(shot))
 assert summary['summaries']['declarui']['first_generation_success']==first
 report=dict(passed=True,rows=80,declarui_scored_pages=len(successes),per_page_metrics=14,
  old_rows_exactly_unchanged=60,protocol_bindings_verified=len(protocol['input_bindings']),
  upstream_files_verified=len(upstream['files']),mean_and_paired_arithmetic_recomputed=True,
  closed_requests=len(closed),inflight=0,maximum_concurrent=maximum,response_model='deepseek-flash',
  request_images_only_source_and_original_detector_crops=True,first_code_available=first,
  compiler_corrections=corrections,failed_code_attempts=dict(counts),unique_renders=len(set(successes)),
  unknown_usage_requests=sum(e.get('usage') is None for e in closed),new_api_calls=0,
  script_sha256=sha(__file__))
 save(N/'INDEPENDENT_AUDIT.json',report);print(json.dumps(report,indent=2))
if __name__=='__main__':main()
