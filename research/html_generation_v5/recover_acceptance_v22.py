"""Complete V22 acceptance after an overstrict table-order audit assertion."""
from pathlib import Path
from datetime import datetime,timezone
import json,subprocess,sys
from viewport_v4.common import ROOT,read,save,sha
from .method_v22 import build,enable_typography
from .evidence_tables_v22 import encode,unpack


def main(node):
    run=ROOT/'outputs/html20-v22-joint-typography-20261110';review=ROOT/'outputs/html20-v22-review-20261110'
    protocol=read(run/'PROTOCOL.json');plan=read(run/'DEVELOPMENT_PLAN.json')
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    assert all(sha(f)==h for f,h in plan['helper_bindings'].items())
    cases=read(protocol['sources']);expected={};enable_typography()
    for page in plan['pilot_pages']:
        expected[page]={}
        for group in cases[page]['entry']['preflight']['groups']:
            body,_,_=build('gpt-5.6-luna',cases[page],group,'dsl')
            expected[page][group['id']]=json.loads(body['input'][0]['content'][0]['text'].split('SHARED_SOURCE_EVIDENCE=',1)[1])
    b=[Path(protocol['sources']),run/'PROTOCOL.json',Path(__file__).resolve(),Path(__file__).with_name('method_v22.py'),
       Path(__file__).with_name('method_v22_packed.py'),Path(__file__).with_name('evidence_tables_v22.py')]
    exp=review/'EVIDENCE_RECOVERY_EXPECTED.json';assert not exp.exists()
    save(exp,dict(evidence=expected,new_api_calls=0,bindings={str(f):sha(f) for f in b}))
    rows=[]
    for model in protocol['models']:
        for page in plan['pilot_pages']:
            for group in cases[page]['entry']['preflight']['groups']:
                for arm in ['dsl','html']:
                    f=run/model/'groups'/page/arm/group['id']/'requests.jsonl'
                    e=next(e for e in [json.loads(s) for s in f.read_text().splitlines()] if e['event']=='started' and e['stage'].endswith('-v1'))
                    req=read(e['request_file']);wire=next(json.loads(t.split('SHARED_SOURCE_EVIDENCE=',1)[1]) for t in req['prompt'] if 'SHARED_SOURCE_EVIDENCE=' in t)
                    assert unpack(wire)==expected[page][group['id']]
                    rows.append(dict(model=model,page=page,group=group['id'],arm=arm,exact_values_match=True,
                        repacked_column_order_differs=encode(unpack(wire))!=wire,request_file=e['request_file'],request_sha256=sha(e['request_file'])))
    assert len(rows)==84
    log=review/'logs/requests-recovery.log'
    with log.open('x') as f:
        subprocess.run([sys.executable,'-m','html_generation_v5.review_v22_recovery','audit',str(run),str(review),'pilot'],cwd=ROOT,check=True,stdout=f,stderr=subprocess.STDOUT)
    audit=read(review/'pilot_AUDIT.json');assert audit['new_physical_calls']==131 and not audit['inflight']
    recovery=review/'AUDIT_RECOVERY.json'
    save(recovery,dict(status='passed',created_utc=datetime.now(timezone.utc).isoformat(),new_api_calls=0,
        cause='The old check required encode(unpack(wire)) to preserve table column order. Unpack inserts common fields before variable fields; re-encoding can reorder columns while preserving every decoded source value. Actual84 initial requests exactly match rebuilt frozen source evidence.',
        first_requests=rows,nonidentical_reencoding_count=sum(r['repacked_column_order_differs'] for r in rows),
        frozen_producers_and_old_failure_log_unchanged=True,
        bindings={str(f):sha(f) for f in [exp,log,review/'logs/requests.log',Path(__file__).resolve(),Path(__file__).with_name('review_v22_recovery.py'),review/'pilot_AUDIT.json']}))
    summary=review/'pilot_SUMMARY.json';native=ROOT/'outputs/html20-v22-pilot-native-20261110/SUMMARY.json'
    assert len(read(summary)['rows'])==45 and read(native)['passed']==read(native)['checked']==9
    assert not read(run/'PILOT_SELECTION.json')['expand_same20']
    for f in [review/'PILOT_PROVENANCE.json',run/'PILOT_SELECTION.json']:
        assert all(sha(p)==h for p,h in read(f)['bindings'].items())
    viewer=ROOT/'outputs/html20-v22-pilot-acceptance-20261110'
    subprocess.run([sys.executable,'-m','html_generation_v5.gallery_pilot_v22',str(summary),str(viewer)],cwd=ROOT,check=True)
    subprocess.run([node,str(ROOT/'research/html_generation_v5/check_gallery_pilot_v22.cjs'),str(summary),str(viewer)],cwd=ROOT,check=True)
    files=[summary,review/'pilot_AUDIT.json',review/'PILOT_PROVENANCE.json',run/'PILOT_SELECTION.json',native,viewer/'QA.json',recovery]
    save(run/'PILOT_CLOSURE.json',dict(status='complete_pending_manual_visual_review',pages=plan['pilot_pages'],observed_cells=45,
        rendered_cells=45,expand_same20=False,new_physical_calls=131,native_typechecked=9,native_rendered=False,inflight=[],
        audit_recovery=str(recovery),bindings={str(f):sha(f) for f in files}))
    print('V22 offline acceptance recovered; manual visual closure remains.',flush=True)


if __name__=='__main__':main(sys.argv[1])
