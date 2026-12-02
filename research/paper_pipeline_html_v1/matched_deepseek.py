"""DeepSeek extension to the same matched ten-page comparison."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import fcntl
from pathlib import Path
import subprocess
from threading import BoundedSemaphore

from paper_flat_track_partition_v1 import repair as partition_flat_track
from paper_media_row_alignment_v1 import repair as align_media_row
from paper_pipeline_v1.clients import ScopedClient, verify_release
from paper_pipeline_v1.policy import LOCAL_BATCH
from paper_pipeline_v1.stage import stage
from uniui.fullpage_metrics import load_srgb
from viewport_v3_live.client import StopRun, TerminalBatch
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.gates import gate

from .compiler import compile_html
from .deepseek_snapshot_pair import MODEL, SNAPSHOT, PinnedLegacy
from .feedback import HtmlEmitter
from .landmarks import lower_landmarks
from .matched_form_recovery import validate
from .matched_ten import PREVIOUS, SOURCE, build_request, common_paint, direct_compose, paint_html, render
from .overall_ten import PromptClient, score
from .overall_ten_feedback import full_one, paired, request_counts
from .web_feedback import gate_inventory

BASE=ROOT/'outputs/html-paper-v1-matched-10-dev-20261109'


def prepare(output):
    previous=read(BASE/'PROTOCOL.json')
    verify_release(previous['release_manifest'],previous['release_sha256'])
    assert all(sha(file)==h for file,h in previous['input_bindings'].items())
    protocol=deepcopy(previous)
    protocol.update(models=[MODEL],snapshot=SNAPSHOT,
        authorization_reference='User asked for DeepSeek in the ongoing matched ten-page evaluation.',
        controls='Direct group HTML uses the corrected static-form review from the start.')
    for page,case in protocol['cases'].items():
        archived=case['models']['gpt-5.6-luna']
        case['models']={MODEL:archived}
    for file in (Path(__file__).resolve(),BASE/'PROTOCOL.json',PREVIOUS/'PROTOCOL.json',
                 Path(__file__).with_name('matched_form_recovery.py'),Path(__file__).with_name('overall_ten_feedback.py'),
                 ROOT/'research/paper_flat_track_partition_v1.py',ROOT/'research/paper_media_row_alignment_v1.py'):
        protocol['input_bindings'][str(file)]=sha(file)
    prior=read(PREVIOUS/'PROTOCOL.json')
    for file,h in prior['input_bindings'].items():
        assert sha(file)==h
        protocol['input_bindings'][file]=h
    output.mkdir(exist_ok=False)
    save(output/'PROTOCOL.json',protocol)


def fragment(send,root,page,index,archived):
    body,images,ids=build_request(read(archived))
    body['model']=MODEL
    for attempt in (1,2):
        text,_=send.call(f'p{page}-html-batch{index}-v{attempt}',body,images)
        (root/f'batch-{index}-v{attempt}.txt').write_text(text,encoding='utf-8')
        value,error=validate(text,ids)
        save(root/f'batch-{index}-v{attempt}.VALIDATION.json',dict(valid=not error,error=error))
        if value is not None:
            return value,attempt
        body['input'][0]['content'].append(dict(type='input_text',text=
            'One validity correction. Preserve the interface. Fix only this validation error: '+error+
            '\nYour previous response:\n'+text))
    raise ValueError('DIRECT_FRAGMENT_CORRECTION_EXHAUSTED:'+str(index)+':'+error)


def dsl_emit(root,old,entry,record,image,node,apply_local_feedback):
    sh,local=[read(old/f'{name}.json') for name in ('shallow','local')]
    groups=entry['preflight']['groups']
    diagnostics=read(old/'render/GeneratedScreen.json')['diagnostics']
    current=old
    steps=[]
    if apply_local_feedback:
        for name,fn in [('flat_track',partition_flat_track),('media_row',align_media_row)]:
            revised,proof=fn(local,entry,image,diagnostics)
            if not proof:continue
            emitter=HtmlEmitter(node)
            candidate=emitter(root/name,sh,revised,entry)
            cap=read(candidate/'render/GeneratedScreen.json')['diagnostics']
            boxes={x['id']:x['box'] for x in cap['dslGeometry']}
            ids='children' if name=='flat_track' else 'media'
            tol=1 if name=='flat_track' else 2
            matched=all(max(abs(a-b) for a,b in zip(boxes[n],target))<=tol
                        for row in proof for n,target in zip(row[ids],row['source_boxes']))
            a,b=gate_inventory(current),gate_inventory(candidate)
            accepted=matched and not(b-a) and (name!='flat_track' or b.total()<a.total())
            steps.append(dict(name=name,accepted=accepted,proof=proof))
            if accepted:
                local,diagnostics,current=revised,cap,candidate
    sh,local,changes=common_paint(sh,local,entry,record,image)
    code,_,dsl=compile_html(sh,local,entry['preflight'])
    code=paint_html(code,record)
    if apply_local_feedback:
        code,_=lower_landmarks(code,dsl)
    final=root/'final';final.mkdir(parents=True,exist_ok=False)
    value=render(final,code,entry,node)
    capture=read(final/'render/GeneratedScreen.json')
    assert capture['diagnostics']==diagnostics
    result=gate(dsl,capture)
    save(final/'STRONG_GATE.json',result)
    save(final/'unified-dsl.json',dsl)
    return dict(status='rendered',ssim=value,folder=str(final),geometry_issues=len(result['issues']),
                paint=changes,steps=steps)


def run(output,node):
    path=output/'PROTOCOL.json'
    protocol=read(path);digest=sha(path)
    assert protocol['models']==[MODEL] and protocol['snapshot']==SNAPSHOT
    verify_release(protocol['release_manifest'],protocol['release_sha256'])
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    source=read(SOURCE/'SOURCES.json')
    prior=read(PREVIOUS/'PROTOCOL.json')
    slots=BoundedSemaphore(5)
    emitter=HtmlEmitter(node)

    def one(page,arm):
        item=source[page];entry=item['entry']; groups=entry['preflight']['groups']
        setup=protocol['cases'][page]
        original=prior['cases'][page]
        budget=setup['models'][MODEL]
        record=read(setup['paint'])
        image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True)
        root=output/MODEL/arm/f'page-{page}'
        root.mkdir(parents=True,exist_ok=False)
        result=dict(status='not_run')
        with (root/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            raw=PinnedLegacy(root);raw.cap=budget['physical_cap']
            client=ScopedClient(raw,lock,path,digest,protocol,MODEL,'full')
            try:
                sh=read(setup['shallow'])
                if arm=='direct_groups':
                    send=PromptClient(client,slots)
                    direct={}
                    attempts=[]
                    for i,file in enumerate(budget['requests'],1):
                        value,attempt=fragment(send,root,page,i,file)
                        direct.update(value);attempts.append(attempt)
                    html,changes=direct_compose(sh,direct,entry,record,image)
                    value=render(root,html,entry,node)
                    result=dict(status='rendered',ssim=value,folder=str(root),attempts=attempts,paint=changes)
                else:
                    send=PromptClient(client,slots,read(original['evidence']))
                    local=[];attempts=[]
                    for i,start in enumerate(range(0,len(groups),LOCAL_BATCH),1):
                        chunk=groups[start:start+LOCAL_BATCH]
                        ids={g['id'] for g in chunk}
                        sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
                        images=[('source viewport',Path(entry['receipt']['reference']))]+[
                            (g['id']+' canonical crop',Path(original['crops'][g['id']])) for g in chunk]
                        value,meta=stage(send,root,page,'local',i,entry,chunk,images,sub,
                                         model=MODEL,source_advances=read(item['source_advances']))
                        local.extend(value['locals']);attempts.append(meta['attempt'])
                    initial=emitter(root/'rendered',sh,{'locals':local},entry)
                    result=dsl_emit(root,initial,entry,record,image,node,False)
                    result.update(attempts=attempts,initial_folder=str(initial))
            except (StopRun,TerminalBatch,AssertionError,ValueError,KeyError,subprocess.SubprocessError) as exc:
                result=dict(status='failed',reason=str(exc))
            finally:
                save(root/'RESULT.json',result)
                print(MODEL,page,arm,result['status'],result.get('reason',''),flush=True)
                client.close()
        if arm=='raw':
            full=output/MODEL/'full'/f'page-{page}'
            full.mkdir(parents=True)
            if result['status']!='rendered':
                complete=dict(status='blocked',reason=result.get('reason'))
            else:
                try:
                    evaluated=full_one(full/'shared-feedback',Path(result['initial_folder']),entry,node)
                    complete=dsl_emit(full,Path(evaluated['folder']),entry,record,image,node,True)
                except (AssertionError,ValueError,KeyError,subprocess.SubprocessError) as exc:
                    complete=dict(status='failed',reason=str(exc))
            save(full/'RESULT.json',complete)
            print(MODEL,page,'full',complete['status'],complete.get('reason',''),flush=True)

    with ThreadPoolExecutor(max_workers=12) as pool:
        futures=[pool.submit(one,page,arm) for page in protocol['pages'] for arm in ('direct_groups','raw')]
        for future in as_completed(futures):future.result()
    summarize(output,protocol)


def summarize(output,protocol):
    from statistics import mean
    arms=('direct_groups','raw','full')
    rows=[]
    for page in protocol['pages']:
        row=dict(page=page)
        for arm in arms:
            root=output/MODEL/arm/f'page-{page}'
            row[arm]=read(root/'RESULT.json')
            row[arm]['usage']=request_counts(root/'requests.jsonl')
        rows.append(row)
    common=[r for r in rows if all(r[a]['status']=='rendered' for a in arms)]
    summary=dict(model=MODEL,reported_snapshot=SNAPSHOT,common_n=len(common),
                 means={a:mean(r[a]['ssim'] for r in common) for a in arms} if common else {},
                 rendered={a:sum(r[a]['status']=='rendered' for r in rows) for a in arms},
                 full_vs_direct=paired(rows,'full','direct_groups'),full_vs_raw=paired(rows,'full','raw'),
                 usage={a:{k:sum(r[a]['usage'].get(k,0) for r in rows) for k in
                           ('physical','input_tokens','output_tokens','seconds')} for a in arms},
                 cells=rows)
    save(output/'SUMMARY.json',summary)
    print({k:v for k,v in summary.items() if k!='cells'},flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('node')
    args=parser.parse_args()
    path=args.output.resolve()
    prepare(path)
    run(path,args.node)


if __name__=='__main__':
    main()
