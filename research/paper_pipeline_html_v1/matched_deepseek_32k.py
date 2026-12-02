"""Run the matched ten-page DeepSeek test with 32K on both arms."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess
from threading import BoundedSemaphore

from paper_pipeline_v1.clients import ScopedClient, verify_release
from paper_pipeline_v1.policy import LOCAL_BATCH
from paper_pipeline_v1.requests import legacy_messages
from paper_pipeline_v1.stage import stage
from uniui.fullpage_metrics import load_srgb
from viewport_v3_live.client import StopRun, TerminalBatch
from viewport_v4.common import ROOT, read, save, sha

from .deepseek_cap_probe import ExtendedPinnedLegacy, WIRE_CAP
from .deepseek_snapshot_pair import MODEL, SNAPSHOT, verified_result
from .feedback import HtmlEmitter
from .matched_deepseek import dsl_emit, fragment, summarize
from .matched_ten import PREVIOUS, SOURCE, direct_compose, render
from .overall_ten import PromptClient
from .overall_ten_feedback import full_one

LOW=ROOT/'outputs/html-paper-v1-matched-deepseek-10-dev-20261109'
PROBE=ROOT/'outputs/html-paper-v1-deepseek-32k-probe-20261109'


def prepare(output):
    protocol=read(LOW/'PROTOCOL.json')
    verify_release(protocol['release_manifest'],protocol['release_sha256'])
    assert all(sha(file)==h for file,h in protocol['input_bindings'].items())
    probe=read(PROBE/'PROTOCOL.json')
    assert all(sha(file)==h for file,h in probe['input_bindings'].items())
    replay={}
    for arm in ('direct_groups','raw'):
        folder=PROBE/arm
        result=read(folder/'RESULT.json')
        assert result['status']=='completed' and result['valid'] and result['snapshot']==SNAPSHOT
        events=[json.loads(line) for line in (folder/'requests.jsonl').read_text().splitlines()]
        event=next(v for v in events if v['event']=='completed')
        assert event['wire_max_tokens']==WIRE_CAP
        replay[arm]=event
        for file in (folder/'RESULT.json',folder/'requests.jsonl',Path(event['response_file'])):
            protocol['input_bindings'][str(file)]=sha(file)
    for file in (LOW/'PROTOCOL.json',PROBE/'PROTOCOL.json',Path(__file__).resolve(),
                 Path(__file__).with_name('deepseek_cap_probe.py')):
        protocol['input_bindings'][str(file)]=sha(file)
    protocol.update(wire_max_tokens=WIRE_CAP,probe_replay=replay,
       authorization_reference='User approved expanding the DeepSeek matched comparison to 32K.',
       inference_budget='Identical input evidence and group-batch schedule. 32768 max_tokens per call on both arms. Original physical caps and one structural correction unchanged.')
    output.mkdir(exist_ok=False)
    save(output/'PROTOCOL.json',protocol)


class ProbeReplay:
    def __init__(self,client,root,event):
        self.client,self.root,self.event=client,root,event

    def call(self,tag,body,images):
        if self.event is None or tag!=self.event['stage']:
            return self.client.call(tag,body,images)
        text=json.dumps(legacy_messages(body),sort_keys=True,ensure_ascii=False)
        if hashlib.sha256(text.encode()).hexdigest()!=self.event['body_sha256']:
            raise StopRun('32K_PROBE_REQUEST_MISMATCH')
        file=Path(self.event['response_file'])
        save(self.root/'REPLAY.json',dict(stage=tag,response=str(file),sha256=sha(file),
                                         wire_max_tokens=WIRE_CAP,usage=self.event['usage']))
        return verified_result(read(file))


def run(output,node):
    manifest=output/'PROTOCOL.json'
    p=read(manifest);digest=sha(manifest)
    verify_release(p['release_manifest'],p['release_sha256'])
    assert p['snapshot']==SNAPSHOT and p['wire_max_tokens']==WIRE_CAP
    assert all(sha(f)==h for f,h in p['input_bindings'].items())
    sources=read(SOURCE/'SOURCES.json')
    prior=read(PREVIOUS/'PROTOCOL.json')
    slots=BoundedSemaphore(5)
    emitter=HtmlEmitter(node)

    def one(page,arm):
        item=sources[page];entry=item['entry']; groups=entry['preflight']['groups']
        setup=p['cases'][page];source_case=prior['cases'][page]
        budget=setup['models'][MODEL]
        record=read(setup['paint'])
        image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True)
        root=output/MODEL/arm/f'page-{page}'
        root.mkdir(parents=True,exist_ok=False)
        result=dict(status='not_run')
        event=p['probe_replay'][arm] if page=='360' else None
        with (root/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            raw=ExtendedPinnedLegacy(root)
            raw.cap=budget['physical_cap']-int(event is not None)
            client=ScopedClient(raw,lock,manifest,digest,p,MODEL,'full')
            wrapped=ProbeReplay(client,root,event)
            try:
                sh=read(setup['shallow'])
                attempts=[]
                if arm=='direct_groups':
                    send=PromptClient(wrapped,slots)
                    direct={}
                    for i,file in enumerate(budget['requests'],1):
                        value,attempt=fragment(send,root,page,i,file)
                        direct.update(value);attempts.append(attempt)
                    html,changes=direct_compose(sh,direct,entry,record,image)
                    result=dict(status='rendered',ssim=render(root,html,entry,node),folder=str(root),paint=changes)
                else:
                    send=PromptClient(wrapped,slots,read(source_case['evidence']))
                    local=[]
                    for i,start in enumerate(range(0,len(groups),LOCAL_BATCH),1):
                        chunk=groups[start:start+LOCAL_BATCH]
                        ids={g['id'] for g in chunk}
                        sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
                        images=[('source viewport',Path(entry['receipt']['reference']))]+[
                            (g['id']+' canonical crop',Path(source_case['crops'][g['id']])) for g in chunk]
                        value,meta=stage(send,root,page,'local',i,entry,chunk,images,sub,
                                         model=MODEL,source_advances=read(item['source_advances']))
                        local.extend(value['locals']);attempts.append(meta['attempt'])
                    initial=emitter(root/'rendered',sh,{'locals':local},entry)
                    result=dsl_emit(root,initial,entry,record,image,node,False)
                    result['initial_folder']=str(initial)
                result['attempts']=attempts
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
        futures=[pool.submit(one,page,arm) for page in p['pages'] for arm in ('direct_groups','raw')]
        for future in as_completed(futures):
            future.result()
    summarize(output,p)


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
