"""Pin a provider-reported DeepSeek snapshot for both arms of this probe."""
import argparse
import fcntl
import hashlib
import json
from pathlib import Path
import re

from paper_pipeline_v1.clients import LegacyClient, ScopedClient, verify_release
from paper_pipeline_v1.requests import legacy_messages
from viewport_v3_live.client import StopRun
from viewport_v4.common import read,save,sha

from .compact_multimodel import ARMS, COMPACT, PAGE
from .compact_prompt_probe import CompactClient
from .feedback import HtmlEmitter
from .source_prompt_controls import Control
from .source_prompt_pilot import INPUT, one

MODEL='deepseek-v4.1-flash'
SNAPSHOT='deepseek-v4.1-flash-1017'


def verified_result(raw):
    if raw['model']!=SNAPSHOT or raw['status']!='completed':
        raise StopRun('DEEPSEEK_SNAPSHOT_MISMATCH')
    text=''.join(c['text'] for block in raw['output'] for c in block['content'] if c['type']=='output_text')
    if re.search(r'(?i)^(?:sorry[, ]*)?(?:i cannot|i can.t|unable to).*(?:policy|permission|access)',text.strip()):
        raise StopRun('PROVIDER_DENIAL_STOP')
    return text,raw


class PinnedLegacy(LegacyClient):
    def __init__(self, root, replay_event=None):
        super().__init__(root,MODEL,2)
        self.replay_event=replay_event

    def call(self, stage, body, images):
        if self.replay_event and stage==self.replay_event['stage']:
            content=legacy_messages(body)
            digest=hashlib.sha256(json.dumps(content,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            if digest!=self.replay_event['body_sha256']:
                raise StopRun('ORIGINAL_RESPONSE_REQUEST_MISMATCH')
            response=Path(self.replay_event['response_file'])
            save(self.root/'REPLAY.json',dict(stage=stage,response=str(response),sha256=sha(response),
                                             pinned_reported_model=SNAPSHOT,new_requests=0))
            return verified_result(read(response))
        try:
            text,raw=super().call(stage,body,images)
        except StopRun:
            stop=self.root/'STOP.json'
            data=read(stop) if stop.exists() else {}
            if data.get('reason')!='unrecognized_response_model' or data.get('actual')!=SNAPSHOT:
                raise
            event=self.events()[-1]
            if event['event']!='completed' or event['stage']!=stage:
                raise
            text,raw=verified_result(read(event['response_file']))
            stop.rename(self.root/f'{stage}.PINNED_IDENTITY.json')
            return text,raw
        return verified_result(raw)


def run(previous, output, node):
    protocol=read(previous/'PROTOCOL.json')
    verify_release(protocol['release_manifest'],protocol['release_sha256'])
    assert all(sha(path)==digest for path,digest in protocol['input_bindings'].items())
    orig=previous/MODEL/'original_prompt'
    stopped=read(orig/'STOP.json')
    assert stopped['actual']==SNAPSHOT
    event=next(v for v in map(json.loads,(orig/'requests.jsonl').read_text().splitlines())
               if v['event']=='completed')
    verified_result(read(event['response_file']))
    protocol.update(models=[MODEL],snapshot=SNAPSHOT,physical_cap_per_arm=2,total_physical_cap=4,
                    scope='Pin exact reported identity in this probe only. Original completed response replayed after request hash check.')
    for path in (previous/'PROTOCOL.json',orig/'STOP.json',orig/'requests.jsonl',Path(event['response_file']),
                 Path(__file__).resolve()):
        protocol['input_bindings'][str(path)]=sha(path)
    output.mkdir(exist_ok=False)
    manifest=output/'PROTOCOL.json'
    save(manifest,protocol)
    digest=sha(manifest)
    sources=read(INPUT/'SOURCES.json')
    evidence=read(COMPACT/'COMPACT_EVIDENCE.json')
    for arm in ARMS:
        root=output/arm;root.mkdir()
        with (root/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            raw=PinnedLegacy(root,event if arm=='original_prompt' else None)
            client=ScopedClient(raw,lock,manifest,digest,protocol,MODEL,'full')
            try:
                selected=Control(client,arm) if arm=='original_prompt' else CompactClient(client,evidence)
                result=one(selected,protocol,sources,MODEL,PAGE,root/f'page-{PAGE}',HtmlEmitter(node))
                print(MODEL,arm,result['status'],result.get('reason',''),flush=True)
            finally:
                client.close()
            if result['status']=='provider_stop':
                break


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('node')
    args=parser.parse_args()
    run(args.previous.resolve(),args.output.resolve(),args.node)


if __name__=='__main__':
    main()
