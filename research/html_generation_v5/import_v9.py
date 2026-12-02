"""Replay completed development receipts under v9; never duplicate paid calls."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
from viewport_v4.common import read,save,sha
from .method_v9 import enable_typography,build,decode
from .runner_v9 import prepare


def run(previous,inputs,output,pages):
    enable_typography();old=read(previous/'PROTOCOL.json');cases=read(old['sources'])
    events=[json.loads(line) for f in previous.glob('*/groups/*/*/*/requests.jsonl') for line in f.read_text().splitlines()]
    closed={e['request_id'] for e in events if e['event'] in ('completed','failed')}
    assert all(e['request_id'] in closed for e in events if e['event']=='started'),'PRODUCER_HAS_INFLIGHT_REQUEST'
    assert all(sha(f)==h for f,h in old['input_bindings'].items())
    prepare(inputs,output);protocol=read(output/'PROTOCOL.json');notes=[];bindings={str(previous/'PROTOCOL.json'):sha(previous/'PROTOCOL.json'),str(Path(__file__).resolve()):sha(__file__)}
    for model in old['models']:
        for page in pages:
            case=cases[page]
            for arm,first_arm,final_arm in [('dsl','raw','generated'),('html','direct_initial','direct_groups')]:
                first_same=True;final_same=True
                parent_first=previous/model/first_arm/f'page-{page}'/'RESULT.json';first_capture=read(parent_first) if parent_first.exists() else dict(status='not_run')
                for group in case['entry']['preflight']['groups']:
                    gid=group['id'];src=previous/model/'groups'/page/arm/gid;dest=output/model/'groups'/page/arm/gid;dest.mkdir(parents=True)
                    # Ledger paths continue to point at immutable provider receipts.
                    for file in src.iterdir():
                        if file.is_file() and file.name not in ('process.lock','FIRST.json','FINAL.json'):
                            shutil.copyfile(file,dest/file.name);bindings[str(file)]=sha(file)
                    old_first=read(src/'FIRST.json');old_final=read(src/'FINAL.json') if (src/'FINAL.json').exists() else deepcopy(old_first)
                    body,_,shallow=build(model,case,group,arm)
                    new_first=deepcopy(old_first);accepted=None
                    for attempt in (1,2):
                        file=src/f'v{attempt}.txt'
                        if not file.exists():continue
                        text=file.read_text();value,report=decode(text,body,case,group,shallow,arm)
                        save(dest/f'IMPORTED_v{attempt}.VALIDATION.json',report)
                        if value is not None:
                            accepted=dict(status='accepted',canonical=value,payload=json.loads(text),attempt=attempt,physical_calls=old_first['physical_calls'],imported_from=str(src/'FIRST.json'),normalization=report.get('transport_normalization',[]));break
                    if accepted is not None:new_first=accepted
                    # A harness interruption with unused budget resumes from its
                    # saved response; it must not be mistaken for cap exhaustion.
                    resumable_failure=new_first['status']!='accepted' and new_first['physical_calls']<2
                    if not resumable_failure:save(dest/'FIRST.json',new_first)
                    same=new_first.get('canonical')==old_first.get('canonical') and new_first['status']==old_first['status'];first_same&=same
                    new_final=None
                    if same and first_capture['status']=='rendered' and (src/'FINAL.json').exists():
                        new_final=deepcopy(old_final)
                        if (src/'geometry.txt').exists():
                            text=(src/'geometry.txt').read_text();value,report=decode(text,body,case,group,shallow,arm)
                            save(dest/'IMPORTED_GEOMETRY_VALIDATION.json',report)
                            if value is not None:new_final.update(canonical=value,payload=json.loads(text),correction_valid=True,normalization=report.get('transport_normalization',[]))
                    if new_final is not None:save(dest/'FINAL.json',new_final)
                    final_same&=new_final is not None and new_final.get('canonical')==old_final.get('canonical')
                    for file in (src/'FIRST.json',src/'FINAL.json'):
                        if file.exists():bindings[str(file)]=sha(file)
                    notes.append(dict(model=model,page=page,arm=arm,group=gid,prior_status=old_first['status'],status=new_first['status'],first_canonical_unchanged=same,final_canonical_unchanged=new_final is not None and new_final.get('canonical')==old_final.get('canonical'),normalization=new_first.get('normalization',[]),inherited_physical_calls=old_final['physical_calls']))
                if first_same and first_capture['status']=='rendered':
                    dest=output/model/first_arm/f'page-{page}';dest.mkdir(parents=True);save(dest/'RESULT.json',dict(first_capture,imported_from=str(parent_first)))
                    shutil.copyfile(parent_first.parent/'CONSTRAINTS.json',dest/'CONSTRAINTS.json')
                if first_same and final_same:
                    for label in ([final_arm,'full'] if arm=='dsl' else [final_arm]):
                        src=previous/model/label/f'page-{page}'/'RESULT.json';dest=output/model/label/f'page-{page}';dest.mkdir(parents=True)
                        save(dest/'RESULT.json',dict(read(src),imported_from=str(src)));bindings[str(src)]=sha(src)
                if parent_first.exists():bindings[str(parent_first)]=sha(parent_first)
    save(output/'IMPORT.json',dict(previous=str(previous),pages=pages,groups=notes,new_paid_calls=0,
        note='Every inherited physical call still consumes the original per-group cap. Completed responses are never re-sent. A recovered page can use only previously unused correction slots; all accepted model content is preserved.'))
    bindings[str(output/'IMPORT.json')]=sha(output/'IMPORT.json');protocol['input_bindings'].update(bindings);protocol.update(imported_from=str(previous),import_manifest=str(output/'IMPORT.json'))
    save(output/'PROTOCOL.json',protocol)
    print(dict(imported_groups=len(notes),recovered_first_groups=sum(n['prior_status']!='accepted' and n['status']=='accepted' for n in notes),changed_final_groups=sum(not n['final_canonical_unchanged'] for n in notes),new_paid_calls=0))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('previous',type=Path);p.add_argument('inputs',type=Path);p.add_argument('output',type=Path);p.add_argument('--pages',nargs='+',required=True)
    a=p.parse_args();run(a.previous.resolve(),a.inputs.resolve(),a.output.resolve(),a.pages)
