"""Count unique physical requests including known token usage from failed responses."""
from collections import Counter
from pathlib import Path
import json
from viewport_v4.common import read,save,sha


def account(roots,output):
    records={};bindings={};ledger_occurrences=0
    for root in roots:
        for file in sorted(root.rglob('requests.jsonl')):
            bindings[str(file)]=sha(file)
            for line in file.read_text().splitlines():
                e=json.loads(line)
                if e['event'] not in ('started','completed','failed'):continue
                ident=e['request_id'];row=records.setdefault(ident,dict(events={},ledgers=set()))
                row['ledgers'].add(str(file))
                if e['event']=='started':ledger_occurrences+=1
                old=row['events'].get(e['event'])
                if old is not None:
                    for key in ('model','body_sha256','request_file','response_file','usage'):
                        assert old.get(key)==e.get(key),(ident,key)
                else:row['events'][e['event']]=e
    rows=[];totals=Counter();tokens=Counter();inflight=[]
    for ident,row in records.items():
        assert 'started' in row['events'],'ORPHAN_TERMINAL_EVENT'
        e=row['events']['started'];request=Path(e['request_file'])
        scope='raw_perception' if '-rawperception-' in e['stage'] else 'image_only' if '-imageonly-' in e['stage'] else 'shared_shallow' if any('/shared-shallow/' in s for s in row['ledgers']) else 'dsl' if '/dsl/' in str(request) else 'html'
        assert not {'completed','failed'}<=set(row['events']),'CONFLICTING_TERMINAL_EVENTS'
        status='completed' if 'completed' in row['events'] else 'failed' if 'failed' in row['events'] else 'inflight'
        totals[(e['model'],scope,status)]+=1
        if status=='inflight':inflight.append(ident)
        terminal=row['events'].get(status,{})
        terminal_usage=terminal.get('usage')
        usage=terminal_usage if isinstance(terminal_usage,dict) else {}
        for key,value in usage.items():
            if isinstance(value,int) and not isinstance(value,bool):tokens[(e['model'],scope,key)]+=value
        rows.append(dict(request_id=ident,model=e['model'],scope=scope,status=status,stage=e['stage'],
            request_file=str(request),request_sha256=sha(request),body_sha256=e['body_sha256'],
            usage=usage,usage_known=isinstance(terminal_usage,dict),billed_cost_usd=terminal.get('amount_usd'),ledger_occurrences=len(row['ledgers']),ledgers=sorted(row['ledgers'])))
    save(output,dict(roots=[str(r) for r in roots],ledger_bindings=bindings,requests=rows,
        unique_physical_calls=len(rows),ledger_call_occurrences=ledger_occurrences,
        reused_occurrences_not_additional_calls=ledger_occurrences-len(rows),inflight=inflight,
        counts=[dict(model=m,scope=a,status=s,count=n) for (m,a,s),n in sorted(totals.items())],
        usage=[dict(model=m,scope=a,field=k,value=v) for (m,a,k),v in sorted(tokens.items())],
        billed_cost_usd=None,attempts_with_unknown_usage=sum(not r['usage_known'] for r in rows),
        accounting_revision='v2 includes provider-reported failed-attempt usage (notably length terminals) and separates image-only/raw-perception scopes; old frozen accounting remains unchanged.',
        interpretation='Unique request IDs count physical attempts once, including failures of unknown billability. Reused receipts across development variants are not new paid calls or independent samples. Prior-day runs are excluded unless explicitly included in roots. Actual billed cost was not obtained; no cost is estimated.'))
    print(dict(unique_calls=len(rows),duplicate_receipt_occurrences=ledger_occurrences-len(rows),inflight=len(inflight)))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);p.add_argument('roots',nargs='+',type=Path)
    a=p.parse_args();account([r.resolve() for r in a.roots],a.output.resolve())
