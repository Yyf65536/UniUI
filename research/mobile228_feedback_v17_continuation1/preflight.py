"""Zero-network tests of actual recovery transport, window, prefix and reuse gates."""
import json,tempfile,shutil
from pathlib import Path
from datetime import timedelta
from unittest.mock import patch
from . import window as w
from .run import N,OLD,MODEL,read,save,sha,validate_history
from mobile_paper20_v1.prompts import baseline
from viewport_v3_live.client import StopRun

def response(empty=False,refusal=False):
    content=[dict(type='refusal',refusal='test refusal')] if refusal else [dict(type='output_text',text='{"tsx":"ok"}')]
    return dict(status='completed',model='deepseek-flash',output=[] if empty else [dict(type='message',content=content)],error=None,incomplete_details=None,content_filters=None,moderation=None,usage=dict(input_tokens=1,output_tokens=1,total_tokens=2),transport=dict(finish_reason='stop'))

def fixture(root,sequence,historical=False):
    root.mkdir();clientdir=root/'client';clientdir.mkdir()
    protocol=dict(run_root=str(root),models=[MODEL],pages=['219'],input_bindings={},physical_cap=4300,logical_cap=3500)
    manifest=root/'PROTOCOL.json';save(manifest,protocol)
    if historical:
        shutil.copy2(OLD/'workers/1/client/requests.jsonl',clientdir/'requests.jsonl');shutil.copy2(OLD/'ALL_REQUESTS.jsonl',root/'ALL_REQUESTS.jsonl')
    c=w.Client.__new__(w.Client);c.root=clientdir;c.run_root=root;c.model=MODEL;c.manifest=manifest;c.manifest_sha=sha(manifest);c.protocol=protocol;c.official=True;c.key='synthetic-test-only'
    calls=[]
    def complete(wire):
        calls.append(wire)
        if not sequence:raise AssertionError('UNBOUNDED_ATTEMPTS')
        value=sequence.pop(0)
        if isinstance(value,Exception):raise value
        return value
    c.complete=complete
    return c,calls

def run():
    before=(N/'ALL_REQUESTS.jsonl').read_bytes();hist=validate_history();checks=[]
    for current,allowed in [(w.START-timedelta(seconds=1),False),(w.START+timedelta(minutes=1),True),(w.END,False),(w.END-timedelta(seconds=240),False)]:
        try:w.require_dispatch(now=current);assert allowed
        except w.WindowClosed:assert not allowed
    checks.append('new18:00 start and09:00/headroom cutoff enforce actual window')
    body,images=baseline(MODEL,read(N/'SOURCES.json')['219'],read(N/'RAW_PERCEPTION.json')['219'],True)
    guard=w.require_dispatch;delays=[]
    with tempfile.TemporaryDirectory() as td,patch.object(w,'require_dispatch',lambda cap=32768:guard(cap,now=w.START+timedelta(minutes=1))),patch.object(w.time,'sleep',lambda value:delays.append(value)):
        td=Path(td)
        c,calls=fixture(td/'historical',[response()],True)
        prefix=(c.root/'requests.jsonl').read_bytes();text,_=c.call('p219-raw_perception-initial',body,images)
        assert text and len(calls)==1 and (c.root/'requests.jsonl').read_bytes().startswith(prefix)
        events=[json.loads(l) for l in (c.root/'requests.jsonl').read_text().splitlines()]
        starts=[e for e in events if e['event']=='started' and e['logical_call']=='p219-raw_perception-initial']
        assert len(starts)==2 and starts[-1]['physical_attempt']==2 and starts[0]['body_sha256']==starts[1]['body_sha256']
        checks.append('219 original request body/hash reproduced exactly; historical attempt1 counted; retry attempt2 succeeds')
        c,calls=fixture(td/'recover',[response(True),response(True),response()]);c.call('p219-raw_perception-initial',body,images)
        assert len(calls)==3 and len(list(c.root.glob('STOP.empty-*.json')))==2 and not (c.root/'STOP.json').exists()
        checks.append('two empty terminals preserve original receipts; third physical attempt can succeed')
        c,calls=fixture(td/'exhaust',[response(True),response(True),response(True)])
        try:c.call('p219-raw_perception-initial',body,images);raise AssertionError('EXPECTED_STOP')
        except StopRun:assert len(calls)==3 and (c.root/'STOP.json').exists()
        checks.append('third empty terminal stops; never a fourth physical attempt')
        c,calls=fixture(td/'refusal',[response(refusal=True)])
        try:c.call('p219-raw_perception-initial',body,images);raise AssertionError('EXPECTED_STOP')
        except StopRun:assert len(calls)==1 and (c.root/'STOP.json').exists() and not list(c.root.glob('STOP.empty-*.json'))
        checks.append('explicit refusal stops immediately and is never eligible for empty-answer retry')
        c,calls=fixture(td/'cap',[response()]);c.protocol['physical_cap']=0
        try:c.call('p219-raw_perception-initial',body,images);raise AssertionError('EXPECTED_CAP_STOP')
        except StopRun:assert not calls
        checks.append('global physical cap blocks before transport')
    assert set(delays)=={5,15}
    original={(r['page'],r['arm']):r for r in read(N/'ORIGINAL_ROWS.json')}
    base=read(N/'BASE_MATRIX.json');changed=[(r['page'],r['arm']) for r in base if r!=original[r['page'],r['arm']]]
    assert changed==[('219','raw_perception')]
    assert all(r==original[r['page'],r['arm']] for r in base if original[r['page'],r['arm']]['status'] in ['success','failed'])
    assert (N/'ALL_REQUESTS.jsonl').read_bytes()==before==(OLD/'ALL_REQUESTS.jsonl').read_bytes()
    checks.append('1434 terminal rows unchanged; only219 incomplete reset for authorized retry; production ledger unchanged')
    result=dict(passed=True,checks=checks,old_artifacts_verified=hist,live_network_calls=0,real_api_credentials_read=False,synthetic_transport_only=True,created=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat())
    save(N/'PREFLIGHT.json',result);print(json.dumps(result))

if __name__=='__main__':run()
