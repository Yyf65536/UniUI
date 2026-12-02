"""Same-snapshot 32K transport check for the two truncated page-360 batches."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
from pathlib import Path
from threading import BoundedSemaphore

from paper_pipeline_v1.clients import ScopedClient,verify_release
from paper_pipeline_v1.policy import LOCAL_BATCH
from paper_pipeline_v1.requests import legacy_messages,request
from paper_pipeline_v1.stage import validate_response
from viewport_v3_live.client import StopRun,TerminalBatch
from viewport_v4.common import read,save,sha

from .deepseek_snapshot_pair import MODEL,SNAPSHOT,PinnedLegacy
from .matched_form_recovery import validate
from .matched_ten import PREVIOUS,SOURCE,build_request
from .overall_ten import PromptClient

PAGE='360'
WIRE_CAP=32768
ARMS=('direct_groups','raw')


class ExtendedPinnedLegacy(PinnedLegacy):
    def __init__(self,root):
        super().__init__(root)
        self.cap=1
        self.raw.max_output_tokens=WIRE_CAP

    def event(self,record):
        if record['event']=='started':
            path=Path(record['request_file'])
            body=read(path)
            body['canonical_budget_field']=body['max_output_tokens']
            body['max_output_tokens']=WIRE_CAP
            body['wire_parameter']='max_tokens'
            save(path,body)
        return super().event(dict(record,wire_max_tokens=WIRE_CAP))


class VerifyRequest:
    def __init__(self,client,expected):
        self.client=client
        self.expected=expected

    def call(self,tag,body,images):
        canonical=json.dumps(legacy_messages(body),sort_keys=True,ensure_ascii=False)
        if hashlib.sha256(canonical.encode()).hexdigest()!=self.expected:
            raise StopRun('SOURCE_PROMPT_CHANGED')
        return self.client.call(tag,body,images)


def run(previous,output):
    protocol=read(previous/'PROTOCOL.json')
    verify_release(protocol['release_manifest'],protocol['release_sha256'])
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    protocol.update(pages=[PAGE],wire_max_tokens=WIRE_CAP,physical_cap_per_arm=1,
        scope='One previously truncated batch per arm, same source and provider snapshot. Same message hash, higher wire cap. Separate from 16K results.')
    expectations={}
    for arm in ARMS:
        root=previous/MODEL/arm/f'page-{PAGE}'
        assert read(root/'RESULT.json')['reason']=='LENGTH_TERMINAL_NO_RETRY'
        path=root/'requests.jsonl'
        failed=next(v for v in map(json.loads,path.read_text().splitlines()) if v['event']=='failed')
        assert failed['transport']['finish_reason']=='length'
        expectations[arm]=failed['body_sha256']
        protocol['input_bindings'][str(path)]=sha(path)
    for f in (Path(__file__).resolve(),previous/'PROTOCOL.json'):
        protocol['input_bindings'][str(f)]=sha(f)
    output.mkdir(exist_ok=False)
    manifest=output/'PROTOCOL.json';save(manifest,protocol)
    digest=sha(manifest)
    item=read(SOURCE/'SOURCES.json')[PAGE];entry=item['entry']
    old=read(PREVIOUS/'PROTOCOL.json')['cases'][PAGE]
    setup=protocol['cases'][PAGE]
    sh=read(setup['shallow']);group=entry['preflight']['groups'][:LOCAL_BATCH]
    ids={g['id'] for g in group}
    subset=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])

    def probe(arm):
        root=output/arm;root.mkdir()
        with (root/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            raw=ExtendedPinnedLegacy(root)
            scoped=ScopedClient(raw,lock,manifest,digest,protocol,MODEL,'full')
            client=VerifyRequest(scoped,expectations[arm])
            result=dict(status='not_run')
            try:
                if arm=='direct_groups':
                    body,images,wanted=build_request(read(setup['models'][MODEL]['requests'][0]))
                    body['model']=MODEL
                    text,response=client.call(f'p{PAGE}-html-batch1-v1',body,images)
                    value,error=validate(text,wanted)
                    result=dict(status='completed',valid=value is not None,validation_error=error)
                else:
                    images=[('source viewport',Path(entry['receipt']['reference']))]+[
                            (g['id']+' canonical crop',Path(old['crops'][g['id']])) for g in group]
                    body,bindings=request(MODEL,'local',entry,group,images,subset,
                                          source_advances=read(item['source_advances']))
                    send=PromptClient(client,BoundedSemaphore(1),read(old['evidence']))
                    text,response=send.call(f'p{PAGE}-local1-v1',body,bindings)
                    _,check=validate_response(text,'local',entry,group,shallow=subset)
                    result=dict(status='completed',valid=check['pipeline_valid'],validation=check['issues'])
                result.update(snapshot=response['model'],usage=response['usage'],
                              finish_reason=response['transport']['finish_reason'])
                (root/'response.txt').write_text(text,encoding='utf-8')
            except (StopRun,TerminalBatch) as exc:
                events=[v for v in raw.events() if v['event']=='failed']
                last=events[-1] if events else {}
                result=dict(status='failed',reason=str(exc),usage=last.get('usage'),
                            snapshot=last.get('response_model'),http_status=last.get('http_status'),
                            finish_reason=(last.get('transport') or {}).get('finish_reason'))
            finally:
                save(root/'RESULT.json',result)
                scoped.close()
            print(arm,result,flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(probe,ARMS))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    run(args.previous.resolve(),args.output.resolve())


if __name__=='__main__':
    main()
