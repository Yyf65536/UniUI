"""Import unchanged initial requests only, preserving their physical budget."""
from pathlib import Path
import json
import shutil
from viewport_v4.common import read,save,sha


def reuse(parent,target,pages):
    a=read(parent/'PROTOCOL.json');b=read(target/'PROTOCOL.json')
    for key in ('sources','models','wire_max_tokens'):assert a[key]==b[key],key
    assert a['group_physical_cap']==2 and b['group_physical_cap']==3
    for protocol in (a,b):assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    # method_v11 delegates every initial/structural request to unchanged v10;
    # only a visual-correction request adds the precision instruction.
    for name in ('method_v10.py','method_v9.py','method_v6.py','method.py'):
        file=str(Path(__file__).with_name(name).resolve());assert a['input_bindings'][file]==b['input_bindings'][file]
    cases=read(b['sources']);planned=[];bindings={str(Path(__file__).resolve()):sha(__file__)};count=0
    for model in b['models']:
        for page in pages:
            for group in cases[page]['entry']['preflight']['groups']:
                for arm in ('dsl','html'):
                    src=parent/model/'groups'/page/arm/group['id'];dst=target/model/'groups'/page/arm/group['id'];assert not dst.exists()
                    first=read(src/'FIRST.json');assert first['status']=='accepted'
                    events=[json.loads(s) for s in (src/'requests.jsonl').read_text().splitlines() if 'geometry' not in json.loads(s)['stage']]
                    starts=[e for e in events if e['event']=='started'];closed={e['request_id'] for e in events if e['event'] in ('completed','failed')}
                    assert len(starts)==first['physical_calls']<=2 and all(e['request_id'] in closed for e in starts)
                    files=[src/'FIRST.json']+[f for f in src.iterdir() if f.is_file() and (f.name in ('v1.txt','v2.txt') or ('VALIDATION.json' in f.name and 'GEOMETRY' not in f.name) or ('FINGERPRINT.json' in f.name and 'geometry' not in f.name))]
                    for f in files:bindings[str(f)]=sha(f)
                    for e in events:
                        for key in ('request_file','response_file'):
                            if e.get(key):bindings[e[key]]=sha(e[key])
                    planned.append((src,dst,files,events));count+=len(starts)
    for src,dst,files,events in planned:
        dst.mkdir(parents=True)
        for f in files:shutil.copyfile(f,dst/f.name)
        (dst/'requests.jsonl').write_text(''.join(json.dumps(e,ensure_ascii=False)+'\n' for e in events))
    save(target/'INITIAL_IMPORT.json',dict(parent=str(parent),pages=pages,groups=len(planned),inherited_physical_calls=count,
        new_paid_calls=0,input_bindings=bindings,initial_builder_unchanged=True,
        semantics='Only terminal initial/structural requests are inherited. Previous visual-correction requests/results remain archived in the parent and are not imported. Each inherited first request still consumes its slot; v12 reserves one separate visual-correction slot after structural validation, with a cap of3 shared by both arms. Fresh previews use the new shared compositor and the same precise diagnostics for both arms. This is development reuse, not independent replication.'))
    print(dict(groups=len(planned),inherited_initial_physical_calls=count,new_paid_calls=0))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('parent',type=Path);p.add_argument('target',type=Path);p.add_argument('pages',nargs='+');a=p.parse_args();reuse(a.parent.resolve(),a.target.resolve(),a.pages)
