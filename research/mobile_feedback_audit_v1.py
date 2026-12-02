"""Read-only arithmetic, render, provenance and patch audit; no API calls."""
import collections, hashlib, json, math, statistics, sys
from datetime import datetime
from pathlib import Path

def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def run(root):
    root=Path(root); protocol=read(root/'PROTOCOL.json'); summary=read(root/'SUMMARY.json')
    rows=read(root/'metrics/RESULTS.json')['rows']; pages=protocol['pages']; arms=list(summary['arms']); keys=summary['metrics']
    assert len(keys)==14 and len(rows)==len(pages)*len(arms)
    index={(r['page'],r['arm']):r for r in rows}
    assert len(index)==len(rows) and set(index)=={(p,a) for p in pages for a in arms}
    assert sha(root/'PROTOCOL.json')==read(root/'PROTOCOL_BINDING.json')['sha256']
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items()),'BOUND_HISTORY_DRIFT'
    common=[p for p in pages if all(index[p,a]['status']=='success' for a in arms)]
    assert summary['common_pages']==common and summary['common_n']==len(common)
    checked=0
    def means(rs,reported):
        nonlocal checked
        for k in keys:
            vals=[r['metrics'][k] for r in rs if r.get('metrics') and isinstance(r['metrics'].get(k),(int,float)) and math.isfinite(r['metrics'][k])]
            got=reported[k]; assert got['n']==len(vals)
            assert got['mean'] is None if not vals else math.isclose(got['mean'],math.fsum(vals)/len(vals),rel_tol=1e-12,abs_tol=1e-12)
            checked+=1
    first={}; successes=0
    for p in pages:
        initial=root/'pages'/p/'initial'; accepted=list(initial.glob('*/ACCEPTED.json'))
        generation=initial/'GENERATION_RESULT.json'; capture=initial/'render/GeneratedScreen.json'
        first[p]=False
        if generation.exists() and capture.exists():
            gen=read(generation); render=read(capture)
            assert gen['all_stages_first']==all(read(f)['attempt']==1 for f in accepted)
            first[p]=gen['all_stages_first'] and render['typechecked'] and not render['pageErrors']
    for r in rows:
        assert r['status'] in ('success','failed')
        if r['status']=='failed':
            assert r['metrics'] is None and r['render_folder'] is None
        else:
            successes+=1; folder=Path(r['render_folder']); capture=read(folder/'render/GeneratedScreen.json')
            entry=read(root/'SOURCES.json')[r['page']]
            assert capture['typechecked'] and not capture['pageErrors']
            assert [capture['width'],capture['height']]==entry['receipt']['canvas']
            assert set(r['metrics'])==set(keys) and all(math.isfinite(v) for v in r['metrics'].values())
            assert sha(folder/'render/GeneratedScreen.png')==r['image_sha256']
        if r['arm'] in ('full','no_visual_feedback'): assert r['first_generation_success']==first[r['page']]
    for a,v in summary['arms'].items():
        rs=[index[p,a] for p in pages]
        assert v['denominator']==len(pages) and v['success']==sum(r['status']=='success' for r in rs)
        assert v['first_generation_success']==sum(r['first_generation_success'] is True for r in rs)
        means(rs,v['own_success']); means([index[p,a] for p in common],v['common_success'])
    for a,pair in summary['paired_full'].items():
        ids=[p for p in pages if index[p,a]['status']==index[p,'full']['status']=='success']
        assert pair['pages']==ids and pair['n']==len(ids)
        means([index[p,'full'] for p in ids],pair['full']);means([index[p,a] for p in ids],pair['comparison'])
    events=[json.loads(x) for x in (root/'ALL_REQUESTS.jsonl').read_text().splitlines()]
    starts={}; ends={}; deadline=datetime.fromisoformat(protocol['deadline'])
    for e in events:
        if e['event'] not in ('started','completed','failed'):continue
        target=starts if e['event']=='started' else ends
        assert e['request_id'] not in target; target[e['request_id']]=e
        assert datetime.fromisoformat(e['timestamp_utc'])<deadline
        assert e.get('endpoint','').startswith('https://api.deepseek.com/')
    assert starts.keys()==ends.keys() and len(starts)<=protocol['physical_cap']
    assert all(e['response_model']=='deepseek-flash' for e in ends.values() if e['outcome']=='success')
    prefix=root/'PRESERVED_SOURCE_V1.json'
    if prefix.exists():
        p=read(prefix);assert hashlib.sha256((root/'ALL_REQUESTS.jsonl').read_bytes()[:p['ledger_prefix_bytes']]).hexdigest()==p['ledger_prefix_sha256']
    native='native' in protocol['method_version'] or 'native_schema_transport' in protocol
    if native: from mobile_feedback_v2_native.feedback import apply_patch,runtime_accept
    else: from mobile_feedback_v2.feedback import apply_patch,runtime_accept
    patch_checks=[]
    for page in pages:
        r=index[page,'full']; f=r.get('feedback',{})
        if not f.get('feedback_accepted'):continue
        d=root/'pages'/page/'position-patch'; target=read(d/'TARGETS.json'); op=read(d/'PATCH.json')['value']
        candidate=Path(f['candidate_folder']);det=read(root/'pages'/page/'deterministic/RESULT.json');before=Path(det['final_folder'])
        assert apply_patch(read(before/'local.json'),op,target)==read(candidate/'local.json')
        assert read(before/'shallow.json')==read(candidate/'shallow.json')
        ok,why=runtime_accept(read(before/'render/GeneratedScreen.json'),read(candidate/'render/GeneratedScreen.json'),read(before/'STRONG_GATE.json'),read(candidate/'STRONG_GATE.json'),target,op)
        assert ok,(page,why);patch_checks.append(page)
    result=dict(passed=True,rows=len(rows),successful_renders=successes,metrics=14,arithmetic_checks=checked,common_n=len(common),first_generation_flags_verified=True,accepted_patch_pages=patch_checks,
        physical_requests=len(starts),ledger_closed=True,history_bindings_verified=len(protocol['input_bindings']),all_requests_before_deadline=True,created=datetime.now().astimezone().isoformat())
    (root/'INDEPENDENT_AUDIT.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    (root/'PROGRESS.json').write_text(json.dumps(dict(status='complete',closed_rows=len(rows),total=len(rows),updated=result['created']),indent=2)+'\n')
    print(json.dumps(result))

if __name__=='__main__':run(sys.argv[1])
