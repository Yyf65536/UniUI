"""Reuse an exactly identical completed request, retaining its budget receipt."""
import json
from pathlib import Path
from viewport_v4.common import read, save, sha


def reuse_visual(parent, run, folder, tag, fingerprint):
    source = parent / folder.relative_to(run)
    receipt = source / (tag + '.FINGERPRINT.json')
    ledger = source / 'requests.jsonl'
    if not receipt.exists() or read(receipt)['sha256'] != fingerprint or not ledger.exists():
        return None
    events = [json.loads(line) for line in ledger.read_text().splitlines()]
    events = [e for e in events if e['stage'] == tag]
    starts = [e for e in events if e['event'] == 'started']
    completed = [e for e in events if e['event'] == 'completed']
    if len(starts) != 1 or len(completed) != 1 or any(e['event'] == 'failed' for e in events):
        return None
    assert starts[0]['request_id'] == completed[0]['request_id']
    response = read(completed[0]['response_file'])
    if response.get('status') != 'completed':
        return None
    bindings = {str(receipt):sha(receipt)}
    for event in events:
        for field in ('request_file', 'response_file'):
            if event.get(field):
                bindings[event[field]] = sha(event[field])
    witness = folder / 'VISUAL_IMPORT.json'
    assert not witness.exists()
    save(witness, dict(parent=str(parent), stage=tag, request_id=starts[0]['request_id'],
        identical_body_fingerprint=fingerprint, new_paid_calls=0, input_bindings=bindings,
        interpretation='Exact request body including preview bytes is unchanged. One prior physical request is inherited and consumes the same slot; this is not an independent replication.'))
    with (folder / 'requests.jsonl').open('a') as stream:
        stream.write(''.join(json.dumps(e,ensure_ascii=False)+'\n' for e in events))
    return ''.join(c['text'] for block in response['output'] for c in block.get('content',[]) if c['type'] == 'output_text')
