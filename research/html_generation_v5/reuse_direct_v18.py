"""Reuse terminal, byte-identical Direct requests without charging again."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from viewport_v4.common import read,save,sha
from .method_v18 import build,enable_typography


def reuse(parent,target,pages,models):
    enable_typography()
    a=read(parent/'PROTOCOL.json');b=read(target/'PROTOCOL.json')
    for key in ('sources','models','group_physical_cap'):
        assert a[key]==b[key],key
    assert set(models)<=set(b['models'])
    assert all(a['wire_max_tokens'][m]==b['wire_max_tokens'][m] for m in models), 'WIRE_BUDGET_CHANGED'
    assert all(sha(f)==h for f,h in a['input_bindings'].items())
    assert all(sha(f)==h for f,h in b['input_bindings'].items())
    cases=read(b['sources']);copies=[];bindings={};groups=[]
    # Check the entire requested import before any mutation.
    for model in models:
        for page in pages:
            case=cases[page]
            for index,group in enumerate(case['entry']['preflight']['groups'],1):
                src=parent/model/'groups'/page/'html'/group['id']
                dst=target/model/'groups'/page/'html'/group['id']
                assert (src/'FIRST.json').exists() and (src/'FINAL.json').exists()
                assert not dst.exists()
                events=[json.loads(s) for s in (src/'requests.jsonl').read_text().splitlines()]
                starts=[e for e in events if e['event']=='started']
                closed={e['request_id'] for e in events if e['event'] in ('completed','failed')}
                assert all(e['request_id'] in closed for e in starts),'PARENT_REQUEST_STILL_ACTIVE'
                body,_,_=build(model,case,group,'html')
                digest=hashlib.sha256(json.dumps(body,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
                fingerprint=src/f'p{page}-html{index}-v1.FINGERPRINT.json'
                assert read(fingerprint)['sha256']==digest,'DIRECT_INITIAL_REQUEST_CHANGED'
                copies.append((src,dst));groups.append(dict(model=model,page=page,group=group['id'],physical_calls=len(starts)))
                for event in events:
                    for key in ('request_file','response_file'):
                        if event.get(key):bindings[event[key]]=sha(event[key])
                for f in src.rglob('*'):
                    if f.is_file() and f.name!='process.lock':bindings[str(f)]=sha(f)
            for arm in ('direct_initial','direct_groups','candidate_html'):
                src=parent/model/arm/f'page-{page}';dst=target/model/arm/f'page-{page}'
                assert (src/'RESULT.json').exists() and not dst.exists()
                copies.append((src,dst))
                for f in src.rglob('*'):
                    if f.is_file():bindings[str(f)]=sha(f)
    for src,dst in copies:
        dst.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(src,dst)
    tag=hashlib.sha256(','.join(pages).encode()).hexdigest()[:10]
    save(target/('DIRECT_IMPORT_'+tag+'.json'),dict(parent=str(parent),pages=pages,groups=groups,input_bindings=bindings,
        new_paid_calls=0,identical_initial_requests_verified=True,
        semantics='Reuse the complete unchanged Direct control, including accepted outputs, failed correction attempts, pre-guard candidates, guard decisions and terminal physical-call receipts. Their original calls still count toward the matched cap; do not add them twice to unique paid expenditure. This is development reuse across method variants, not an independent Direct replicate.'))
    print(dict(imported_groups=len(groups),inherited_physical_calls=sum(g['physical_calls'] for g in groups),new_paid_calls=0))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('parent',type=Path);p.add_argument('target',type=Path);p.add_argument('pages',nargs='+')
    p.add_argument('--models',nargs='+',required=True)
    a=p.parse_args();reuse(a.parent.resolve(),a.target.resolve(),a.pages,a.models)
