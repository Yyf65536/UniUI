"""Independent raw-row arithmetic, full-cohort provenance and request closure checks."""
from .common import *
from .render import ARMS
from mobile_flutter20_v1.report import METRICS,LOWER
from collections import Counter
from datetime import datetime
from copy import deepcopy
from viewport_v8.feedback_v5 import protected
from mobile_feedback_v2_format.feedback import nodes
import math,hashlib

def filehash(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for part in iter(lambda:f.read(8*1024*1024),b''):h.update(part)
 return h.hexdigest()
def validate_assets():
 root=ROOT/'outputs/mobile-declarui20-v1-20261119';files=read(root/'UPSTREAM_FREEZE.json')['files'];weights=read(root/'WEIGHTS.json')
 for f,h in {**files,**weights}.items():assert filehash(f)==h,'UPSTREAM_OR_WEIGHT_DRIFT:'+f
 return dict(upstream_files=len(files),weights=len(weights),passed=True)
def finite(x):return type(x) in (float,int) and math.isfinite(x)
def avg(xs):return math.fsum(xs)/len(xs) if xs else None
def equal(a,b):assert a==b or a is not None and b is not None and math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12),(a,b)
def arithmetic(rows,summary,pages):
 ix={(r['page'],r['arm']):r for r in rows}
 for a,item in summary['arms'].items():
  assert item['denominator']==len(pages) and item['status_counts']==dict(Counter(ix[p,a]['status'] for p in pages))
  for m in METRICS:
   ps=[p for p in pages if ix[p,a]['status']=='success' and finite((ix[p,a]['metrics'] or {}).get(m))]
   v=item['metrics'][m];assert v['pages']==ps and v['n']==len(ps);equal(v['mean'],avg([ix[p,a]['metrics'][m] for p in ps]))
 for m,v in summary['primary_common'].items():
  ps=[p for p in pages if all(ix[p,a]['status']=='success' and finite((ix[p,a]['metrics'] or {}).get(m)) for a in ARMS[:3])]
  assert v['pages']==ps and v['n']==len(ps)
  for a in ARMS[:3]:equal(v['means'][a],avg([ix[p,a]['metrics'][m] for p in ps]))
 for a,mm in summary['paired'].items():
  for m,v in mm.items():
   ps=[p for p in pages if all(ix[p,b]['status']=='success' and finite((ix[p,b]['metrics'] or {}).get(m)) for b in ('flutter_feedback',a))]
   assert v['pages']==ps and v['n']==len(ps)
   equal(v['feedback_mean'],avg([ix[p,'flutter_feedback']['metrics'][m] for p in ps]));equal(v['comparator_mean'],avg([ix[p,a]['metrics'][m] for p in ps]))
   ds={p:ix[p,'flutter_feedback']['metrics'][m]-ix[p,a]['metrics'][m] for p in ps};assert v['page_deltas']==ds;equal(v['delta'],avg(list(ds.values())))
   bs={p:(-d if m in LOWER else d) for p,d in ds.items()}
   assert v['better']==[p for p,b in bs.items() if b>1e-9] and v['equal']==[p for p,b in bs.items() if abs(b)<=1e-9] and v['worse']==[p for p,b in bs.items() if b< -1e-9]

def main():
 assert not (N/'INDEPENDENT_AUDIT.json').exists()
 protocol=read(N/'PROTOCOL.json');history=read(N/'HISTORY_BINDINGS.json')
 for f,h in {**history,**protocol['input_bindings']}.items():assert filehash(f)==h,'HASH_DRIFT:'+f
 assets=validate_assets();assert read(N/'STATIC_PREFLIGHT.json')['passed'] and read(N/'FINAL_STATIC_VALIDATION.json')['passed']
 rows=read(N/'COMPARISON_ROWS.json');s=read(N/'SUMMARY.json');ix={(r['page'],r['arm']):r for r in rows}
 assert len(rows)==len(ix)==300 and set(ix)=={(p,a) for p in PAGES for a in ARMS}
 for r in rows:
  if r['status']=='success':
   assert set(r['metrics'])==set(METRICS)
   folder=Path(r['render_folder']);cap=read(folder/'render/GeneratedScreen.json');source=read(SOURCES)[r['page']]['receipt']
   assert cap['typechecked'] and cap['pageErrors']==[] and not cap['os_chrome_included']
   assert [cap['width'],cap['height']]==source['canvas']
   assert sha(folder/'render/GeneratedScreen.png')==cap['screenshot_sha256']==r['image_sha256']
   assert sha(folder/'GeneratedScreen.dart')==r['source_sha256']
   assert [v['image_sha256'] for v in r['ocr_bindings']]==[source['reference_sha256'],r['image_sha256']]
  else:assert r['metrics'] is None and r['render_folder'] is None
 for p in ('120','151','196'):
  for a in ('flutter_feedback','no_visual_feedback','rn_transfer'):assert ix[p,a]['status']=='failed' and ix[p,a]['metrics'] is None
 arithmetic(rows,s,PAGES)
 for name,v in s['strata'].items():arithmetic(rows,v,[r['page'] for r in read(N/'COHORT.json')['rows'] if r['origin']==name])
 events=[json.loads(t) for t in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()];active=set();starts=[];completed=[];failed=[];peak=0
 for e in events:
  rid=e['request_id']
  if e['event']=='started':
   assert rid not in active;active.add(rid);starts.append(e);peak=max(peak,len(active))
   t=datetime.fromisoformat(e['timestamp_utc']);assert datetime.fromisoformat(protocol['time_window']['start'])<=t<datetime.fromisoformat(protocol['time_window']['end'])
   assert e['endpoint']=='https://api.deepseek.com/responses' and e['wire_model']=='deepseek-flash'
  elif e['event'] in ('completed','failed'):
   assert rid in active;active.remove(rid);(completed if e['event']=='completed' else failed).append(e)
 assert not active and peak<=2 and len(starts)<=protocol['physical_cap']
 assert len({(e['client_folder'],e['logical_call']) for e in starts})<=protocol['logical_cap']
 for e in completed:assert e['response_model']=='deepseek-flash'
 feedback=[]
 for p in PAGES:
  f=N/'pages'/p/'feedback/RESULT.json'
  if not f.exists() or read(f)['status']!='success':continue
  row=read(f);final=Path(row['render_folder']);value=deepcopy(read(final/'local.json'));index=nodes(value);refine=Path(row['refinement']).parent;axis=[]
  for step in read(refine/'RESULT.json')['steps']:
   if step['stage']=='axis' and step['accepted']:
    for op in read(refine/(step['label']+'-PROPOSAL.json'))['changes']:
     assert op['field']=='kind' and op['source_support'];index[op['node']]['kind']=op['before'];axis.append(op)
  assert protected(read(N/'pages'/p/'initial/local.json'))==protected(value)
  cap=read(final/'render/GeneratedScreen.json')
  for ident,node in nodes(read(final/'local.json')).items():
   if node['kind']=='text':
    fragments=[x for x in cap['text_fragments'] if x['id']==ident];assert len(fragments)==1 and fragments[0]['text']==node['text']
  feedback.append(dict(page=p,content_tree_actions_preserved=True,source_supported_axis_changes=axis,patch_reason=row['patch']['reason']))
 audit=dict(passed=True,total_rows=300,metrics=14,full60_denominators=True,arithmetic_common_paired_stratified_pass=True,
  input_bindings=len(protocol['input_bindings']),history_bindings=len(history),assets=assets,
  requests=dict(started=len(starts),completed=len(completed),failed=len(failed),inflight=0,peak=peak,response_models=dict(Counter(e['response_model'] for e in completed))),
  feedback_content_checks=feedback,local_candidate_error_files=[str(p) for p in N.glob('pages/**/*-ERROR.json')],created=now())
 save(N/'INDEPENDENT_AUDIT.json',audit);print(json.dumps(audit['requests']),flush=True)
if __name__=='__main__':main()
