#!/usr/bin/env python3
"""Export per-page CSV and verify the revised RQ1/RQ2 tables from saved numbers."""
from pathlib import Path
import json,csv,math,importlib.util
from statistics import fmean
ROOT=Path(__file__).resolve().parents[1];R=ROOT/'replication';OUT=R/'tables';OUT.mkdir(exist_ok=True)
def read(n):return json.loads((R/n).read_text())
def finite(v):return type(v) in (float,int) and math.isfinite(v)
d=read('saved/analysis_input.json');native=read('backend60_rows.json');rq=read('rn228_external_rows.json');f=read('frozen_mobile60.json')
metrics=list(d['html_expected_metrics'])
records=[{**r,'backend':r['domain']} for r in d['rows']]
records += [{**r,'backend':'RN-Web-external'} for r in rq if r['arm'] in ['full','declarui','image_only']]
records += [{**r,'backend':'60-'+b} for b,rs in native.items() for r in rs]
with (OUT/'per_page.csv').open('w',newline='') as s:
 w=csv.DictWriter(s,fieldnames=['backend','page','arm','status',*metrics]);w.writeheader()
 for r in records:w.writerow({**{k:r.get(k) for k in ['backend','page','arm','status']},**{k:(r.get('metrics') or {}).get(k) for k in metrics}})
spec=importlib.util.spec_from_file_location('native_stats',ROOT/'archive/arkts60/postrun60.py');a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
pages=sorted({r['page'] for r in native['ArkTS']},key=int)
assert len(pages)==60
native_checks=0
for backend,rs in native.items():
 for arm,v in f['execution'][backend].items():
  selected=[r for r in rs if r['arm']==arm]
  assert len(selected)==v['planned']==60
  assert sum(r['status']=='success' for r in selected)==v['target_success']
  assert sum(bool(r.get('render_folder')) for r in selected)==v['png']
  built=a.count_execution(selected,backend)[arm]['built']
  assert built==v['built'],(backend,arm,built,v['built'])
 for arms,reference in [(a.MAIN,f['common'][backend])]+([( ['arkts_feedback',arm],f['ablation'][backend][arm]) for arm in ['initial_transfer','rn_transfer']] if backend in ['Flutter','ArkTS'] else []):
  got=a.aggregate(rs,arms,pages,True)
  for metric,expected in reference.items():
   assert got[metric]==expected,(backend,metric)
   native_checks+=1
both=[{**r,'arm':b+'_'+r['arm']} for b in ['ArkTS','Flutter'] for r in native[b] if r['arm'] in a.MAIN]
got=a.aggregate(both,[b+'_'+arm for b in ['ArkTS','Flutter'] for arm in a.MAIN],pages)
for metric,expected in f['six'].items():assert got[metric]==expected
# The independent RQ1 comparator has its own 134/133 common denominator.
index={(r['page'],r['arm']):r for r in rq};arms=['full','declarui','image_only']
assert len({r['page'] for r in rq})==228
assert [sum(r['status']=='success' for r in rq if r['arm']==arm) for arm in arms]==[214,226,148]
summary=[]
for metric in ['ssim_rgb_fullframe_v1','lpips_alex_v01','text_box_iou_coverage']:
 valid=[str(p) for p in range(1,229) if all(index[str(p),arm]['status']=='success' and finite((index[str(p),arm].get('metrics') or {}).get(metric)) for arm in arms)]
 assert len(valid)==(133 if metric=='text_box_iou_coverage' else 134)
 summary.append({'metric':metric,'n':len(valid),'means':{arm:fmean(index[p,arm]['metrics'][metric] for p in valid) for arm in arms}})
(OUT/'rn228_external_table.json').write_text(json.dumps(summary,indent=2)+'\n')
lines=['Backend | Metric | n | UniUI | DeclarUI | Direct','--- | --- | ---: | ---: | ---: | ---:']
for backend in native:
 got=a.aggregate(native[backend],a.MAIN,pages)
 for metric in a.PRIMARY:
  v=got[metric];lines.append(' | '.join([backend,metric,str(v['n']),*[f"{v['means'][arm]:.6f}" for arm in a.MAIN]]))
(OUT/'backend60_table.md').write_text('\n'.join(lines)+'\n')
print(f'Exported {len(records)} per-page rows; verified RN228 134/133 denominators, {native_checks} backend contrasts and six-arm native intersection; failures preserved')
