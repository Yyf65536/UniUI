"""Post-run arithmetic, complete-denominator, provenance and semantic audit."""
from pathlib import Path
from collections import Counter
from copy import deepcopy
import statistics,math,json
from datetime import datetime
from .common import ROOT,N,read,save,sha,now
from .run import ARMS
from .window import START,END
from mobile_feedback_v17.pipeline import compile_checked
from PIL import Image

LOWER={'lpips_alex_v01','mae_rgb_01','rmse_rgb_01','deltaE2000_pixel_mean','deltaE2000_pixel_p95','matched_center_distance_diagonal'}

def semantics(local):
    value=deepcopy(local)
    def walk(n):
        if n.get('children'):
            n.pop('style',None)
            if n['kind'] in ('row','column'):n['kind']='flow_container'
        for c in n.get('children',[]):walk(c)
    for g in value['locals']:walk(g['root'])
    return value

def run():
    p=read(N/'PROTOCOL.json') if (N/'PROTOCOL.json').exists() else read(N/'SOURCE_PROTOCOL.json');assert all(sha(f)==h for f,h in p['input_bindings'].items())
    mp=read(N/'metrics/PROTOCOL.json');assert all(sha(f)==h for f,h in mp['inputs'].items())
    rows=read(N/'metrics/RESULTS.json')['rows'];ix={(r['page'],r['arm']):r for r in rows};pages=list(map(str,range(1,86)))
    assert len(ix)==len(rows)==85*len(ARMS) and set(ix)=={(page,arm) for page in pages for arm in ARMS}
    sources=read(N/'SOURCES.json') if (N/'SOURCES.json').exists() else read(ROOT/'outputs/mobile-feedback20-e2e-v16-20261116/SOURCES.json');semantic_checks=0;render_checks=0
    for r in rows:
        if r['status']!='success':assert r['metrics'] is None and r['render_folder'] is None;continue
        f=Path(r['render_folder']);capture=read(f/'render/GeneratedScreen.json')
        assert capture['typechecked'] and not capture['pageErrors'];assert len(r['metrics'])==14
        assert all(type(v) in (int,float) and math.isfinite(v) for v in r['metrics'].values())
        assert compile_checked(read(f/'shallow.json'),read(f/'local.json'),sources[r['page']])[1]==(f/'GeneratedScreen.tsx').read_text()
        with Image.open(f/'render/GeneratedScreen.png') as im:assert list(im.size)==sources[r['page']]['receipt']['canvas']
        assert r['geometry_pass']==read(f/'STRONG_GATE.json')['geometry_check_passed'];render_checks+=1
    for page in pages:
        a=ix[page,'no_visual_feedback']
        for arm in ARMS[1:]:
            b=ix[page,arm]
            if a['status']==b['status']=='success':
                assert semantics(read(Path(a['render_folder'])/'local.json'))==semantics(read(Path(b['render_folder'])/'local.json'));semantic_checks+=1
    events=[json.loads(s) for s in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()]
    starts={e['request_id']:e for e in events if e['event']=='started'}
    ends={e['request_id']:e for e in events if e['event'] in ('completed','failed')}
    assert len(starts)==sum(e['event']=='started' for e in events)
    assert len(ends)==sum(e['event'] in ('completed','failed') for e in events)
    assert starts.keys()==ends.keys() and len(starts)<=975
    assert all(START<=datetime.fromisoformat(e['timestamp_utc'])<END for e in starts.values())
    assert all(datetime.fromisoformat(e['timestamp_utc'])<=END for e in ends.values())
    assert sum('grouping' in Path(e['client_folder']).parts for e in starts.values())<=390
    for e in events:
        assert Path(e['client_folder']).is_relative_to(N)
        assert e['endpoint'] in ['https://api.deepseek.com/chat/completions','https://api.deepseek.com/responses']
        if e.get('response_file'):
            assert Path(e['response_file']).is_relative_to(N)
            raw=read(e['response_file']);assert raw.get('model') in ['deepseek-flash','deepseek-v4.1-flash-1017']
    keys=next(r['metrics'].keys() for r in rows if r['metrics'])
    finite=lambda x:type(x) in (int,float) and math.isfinite(x)
    summaries={}
    for arm in ARMS:
        rs=[ix[page,arm] for page in pages];ok=[r for r in rs if r['status']=='success']
        summaries[arm]=dict(denominator=85,status_counts=dict(Counter(r['status'] for r in rs)),render_success=len(ok),
            initial_dsl_first_pass=sum(r['first_generation_success'] is True for r in rs),strict_geometry_pass=sum(r.get('geometry_pass') is True for r in rs),
            means={k:dict(n=len(v:=[r['metrics'][k] for r in ok if finite(r['metrics'][k])]),mean=statistics.fmean(v) if v else None) for k in keys})
    comparisons={}
    for arm in ['no_visual_feedback','previous_feedback','feedback_v10']:
        comparisons[arm]={}
        for k in keys:
            same=[page for page in pages if all(ix[page,a]['status']=='success' and finite(ix[page,a]['metrics'][k]) for a in ['full',arm])]
            ds={page:ix[page,'full']['metrics'][k]-ix[page,arm]['metrics'][k] for page in same};sign=-1 if k in LOWER else 1
            other=[v for page,v in ds.items() if int(page)>20]
            comparisons[arm][k]=dict(n=len(same),pages=same,baseline=statistics.fmean(ix[page,arm]['metrics'][k] for page in same) if same else None,
                revised=statistics.fmean(ix[page,'full']['metrics'][k] for page in same) if same else None,
                delta=statistics.fmean(ds.values()) if ds else None,improved=sum(v*sign>1e-10 for v in ds.values()),worse=sum(v*sign<-1e-10 for v in ds.values()),unchanged=sum(abs(v)<=1e-10 for v in ds.values()),page_deltas=ds,extension65_n=len(other),extension65_delta=statistics.fmean(other) if other else None)
    strata={}
    for label,subset in [('development20',pages[:20]),('extension65',pages[20:]),('all85',pages)]:
        stats={}
        for arm in ARMS:
            rs=[ix[page,arm] for page in subset];ok=[r for r in rs if r['status']=='success']
            stats[arm]=dict(denominator=len(subset),status_counts=dict(Counter(r['status'] for r in rs)),render_success=len(ok),initial_dsl_first_pass=sum(r['first_generation_success'] is True for r in rs),strict_geometry_pass=sum(r.get('geometry_pass') is True for r in rs),means={k:dict(n=len(v:=[r['metrics'][k] for r in ok if finite(r['metrics'][k])]),mean=statistics.fmean(v) if v else None) for k in keys})
        paired={}
        for arm in ARMS[:-1]:
            paired[arm]={}
            for k in keys:
                same=[page for page in subset if all(ix[page,a]['status']=='success' and finite(ix[page,a]['metrics'][k]) for a in ['full',arm])]
                ds={page:ix[page,'full']['metrics'][k]-ix[page,arm]['metrics'][k] for page in same};sign=-1 if k in LOWER else 1
                paired[arm][k]=dict(n=len(same),pages=same,baseline=statistics.fmean(ix[page,arm]['metrics'][k] for page in same) if same else None,revised=statistics.fmean(ix[page,'full']['metrics'][k] for page in same) if same else None,delta=statistics.fmean(ds.values()) if ds else None,improved=sum(v*sign>1e-10 for v in ds.values()),worse=sum(v*sign<-1e-10 for v in ds.values()),unchanged=sum(abs(v)<=1e-10 for v in ds.values()),page_deltas=ds)
        strata[label]=dict(summaries=stats,comparisons=paired)
    result=dict(passed=True,rows=85*len(ARMS),render_checks=render_checks,semantic_checks=semantic_checks,metrics=14,historical_bindings=len(p['input_bindings']),physical_requests=len(starts),ledger_closed=True,
        strata=strata,outcome_counts=dict(Counter(e.get('outcome') for e in ends.values())),summaries=summaries,comparisons=comparisons,
        request_window_verified=dict(start=START.isoformat(),end=END.isoformat(),first=min((e['timestamp_utc'] for e in starts.values()),default=None),last_end=max((e['timestamp_utc'] for e in ends.values()),default=None)),
        limitations=['All85 were exposed to earlier source-adapter development. First20 reuse audited prior outputs;65 new outputs under v17 frozen before this extension. Not heldout.','Cached fixed source OCR/UIED reused, not full uncached runtime.','Fresh GUIGroup borrowed upstream; not an independent paper contribution.','Four checkpoints compare feedback on shared initial DSL and same compiler. No direct-RN or other-model experiment in this expansion.','All85 included; strict geometry separate. No composite, quality rerolls or per-page version selection. No expansion beyond85.'],created=now())
    save(N/'SUMMARY.json',result);save(N/'INDEPENDENT_AUDIT.json',dict(passed=True,summary_sha256=sha(N/'SUMMARY.json'),physical_requests=len(starts),rows=85*len(ARMS),created=now()))
    save(N/'ACTIVE_HANDOFF.json',dict(status='complete_pending_user_report',pid=None,scope=85,no_automatic_expansion=True,summary=str(N/'SUMMARY.json'),updated=now()))
    print(json.dumps({a:{k:v for k,v in c.items() if k in ['ssim_rgb_fullframe_v1','lpips_alex_v01','text_box_iou_coverage','matched_center_distance_diagonal']} for a,c in comparisons.items()}))

if __name__=='__main__':run()
