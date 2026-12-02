"""Read-only audit of physical attempts, length ladders and correction stages."""
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timezone
import argparse,json
from viewport_v4.common import ROOT,read,save,sha
from .length_policy_v1 import LADDERS


def audit(root,closed=False):
    protocol=read(root/'PROTOCOL.json');assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    events=[json.loads(s) for f in root.rglob('requests.jsonl') for s in f.read_text().splitlines()];starts={};ends={};bylogical=defaultdict(list)
    for e in events:
        if e['event']=='started':
            assert e['request_id'] not in starts;starts[e['request_id']]=e
            assert e['model'] in protocol['models']
            assert any(e['logical_call'].startswith('p'+p+'-') for p in protocol['pages'])
            assert e['wire_max_tokens'] in LADDERS[e['model']]
            req=read(e['request_file']);assert req['body_sha256']==e['body_sha256'] and req['max_output_tokens']==e['wire_max_tokens']
            assert req['endpoint']==('https://api.openai.com/v1/responses' if e['model'].startswith('gpt-') else 'https://gateway.example.invalid/v1/chat/completions')
            assert req['sdk_retries']==0 and req['reasoning_effort']=='low'
            for image in req['images']:assert sha(image['path'])==image['sha256']
            bylogical[(str(Path(e['request_file']).parent.parent),e['logical_call'])].append((e,req))
        elif e['event'] in ('completed','failed'):
            assert e['request_id'] not in ends;ends[e['request_id']]=e
    assert set(ends)<=set(starts)
    inflight=set(starts)-set(ends)
    if closed:assert not inflight
    for key,calls in bylogical.items():
        tiers=defaultdict(list)
        for e,r in calls:tiers[e['wire_max_tokens']].append(e)
        for tier,attempts in tiers.items():
            assert len(attempts)<=3 and len({e['body_sha256'] for e in attempts})==1
        # Length escalation may alter the cap/deadline only, never task evidence.
        assert all(r['prompt']==calls[0][1]['prompt'] and r['images']==calls[0][1]['images'] for _,r in calls)
    correction=[]
    for f in root.glob('*/groups/*/*/*/FINAL.json'):
        r=read(f);correction.append(dict(file=str(f),status=r['status'],attempt=r.get('attempt'),visual_correction_attempted=r.get('correction_attempted',False),
            visual_correction_valid=r.get('correction_valid'),correction_error=r.get('correction_error')))
    report=dict(updated_utc=datetime.now(timezone.utc).isoformat(),root=str(root),status='closed_audit_passed' if not inflight else 'active_audit_passed',protocol_sha256=sha(root/'PROTOCOL.json'),
        physical_started=len(starts),physical_terminal=len(ends),logical_calls=len(bylogical),
        terminal_outcomes=dict(Counter(e['outcome'] for e in ends.values())),inflight=[starts[k] for k in inflight],
        cap_distribution=dict(Counter(e['wire_max_tokens'] for e in starts.values())),
        transport_retry_attempts=sum(e['physical_attempt']>1 for e in starts.values()),length_events=[e for e in events if e['event']=='length_escalation'],
        unknown_usage_attempts=sum(not isinstance(e.get('usage'),dict) for e in ends.values()),billed_cost_usd=None,
        correction_outcomes=correction,frozen_inputs_unchanged=True,all_attempts_preserved=True)
    save(root/('CLOSED_AUDIT.json' if closed else 'ACTIVE_AUDIT.json'),report)
    print(root.name,report['status'],len(starts),'physical',len(inflight),'inflight',flush=True)
    return report


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('root',type=Path);a.add_argument('--closed',action='store_true');v=a.parse_args();audit(v.root.resolve(),v.closed)
