"""Replay valid static forms and run only a previously skipped matched batch."""
import argparse
import fcntl
from pathlib import Path
import re

from paper_pipeline_v1.clients import LegacyClient, OfficialClient, ScopedClient, verify_release
from uniui.fullpage_metrics import load_srgb
from viewport_v3.errors import parse_json
from viewport_v3_live.client import StopRun,TerminalBatch
from viewport_v4.common import read,save,sha
from viewport_v8.probe import system_proxy

from .matched_ten import FragmentReview, SOURCE, build_request, direct_compose, render

PAGE='2818'


class FormReview(FragmentReview):
    allowed=FragmentReview.allowed|{'form'}


def validate(text,ids):
    data,errors=parse_json(text,'direct_html_groups')
    if errors or not isinstance(data,dict) or set(data)!={'groups'}:
        return None,'JSON groups envelope'
    items=data['groups']
    if not isinstance(items,dict) or set(items)!=set(ids):
        return None,'incorrect group IDs'
    for gid,value in items.items():
        if (not isinstance(value,dict) or set(value)!={'html','background'}
            or not isinstance(value['html'],str) or not value['html'].strip()
            or value['background'] is not None and
            (not isinstance(value['background'],str) or not re.fullmatch(r'#[0-9a-fA-F]{6}$',value['background']))):
            return None,'invalid fragment fields in '+gid
        p=FormReview()
        p.feed(value['html']);p.close()
        if p.issues or p.stack:
            return None,gid+' '+', '.join((p.issues+['unclosed '+x for x in p.stack])[:8])
    return items,None


def run(previous,output,node):
    protocol=read(previous/'PROTOCOL.json')
    verify_release(protocol['release_manifest'],protocol['release_sha256'])
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    output.mkdir(exist_ok=False)
    protocol.update(pages=[PAGE],scope='Validation harness correction only. Native static forms allowed; URL and script bans unchanged. Replay earlier response and run only missing batches within original physical cap.')
    for file in (previous/'PROTOCOL.json',Path(__file__).resolve()):
        protocol['input_bindings'][str(file)]=sha(file)
    for model in protocol['models']:
        old=previous/model/'direct_groups'/f'page-{PAGE}'
        for f in [old/'RESULT.json',old/'requests.jsonl',*old.glob('batch-*-v*.txt')]:
            protocol['input_bindings'][str(f)]=sha(f)
        assert 'unknown element form' in read(old/'RESULT.json')['reason']
    manifest=output/'PROTOCOL.json';save(manifest,protocol)
    digest=sha(manifest)
    proxy=system_proxy()
    entry=read(SOURCE/'SOURCES.json')[PAGE]['entry']
    image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True)
    record=read(protocol['cases'][PAGE]['paint'])
    from concurrent.futures import ThreadPoolExecutor
    import json

    def recover(model):
        setup=protocol['cases'][PAGE]['models'][model]
        old=previous/model/'direct_groups'/f'page-{PAGE}'
        count=sum(r['event']=='started' for r in map(json.loads,(old/'requests.jsonl').read_text().splitlines()))
        remaining=setup['physical_cap']-count
        root=output/model/f'page-{PAGE}';root.mkdir(parents=True)
        result=dict(status='failed',reason='uninitialized')
        reused=[];groups={}
        with (root/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            raw=(OfficialClient(root,model,remaining,proxy) if model==protocol['models'][0]
                 else LegacyClient(root,model,remaining))
            client=ScopedClient(raw,lock,manifest,digest,protocol,model,'full')
            try:
                for i,f in enumerate(setup['requests'],1):
                    body,bindings,ids=build_request(read(f))
                    cached=sorted(old.glob(f'batch-{i}-v*.txt'))
                    if cached:
                        selected=None
                        for receipt in cached:
                            selected,error=validate(receipt.read_text(encoding='utf-8'),ids)
                            if selected:
                                reused.append(dict(batch=i,file=str(receipt),sha256=sha(receipt)))
                                break
                        if not selected:
                            raise ValueError('original saved batch still invalid:'+error)
                        groups.update(selected)
                        continue
                    for attempt in (1,2):
                        text,_=client.call(f'p{PAGE}-html-batch{i}-v{attempt}',body,bindings)
                        (root/f'batch-{i}-v{attempt}.txt').write_text(text,encoding='utf-8')
                        selected,error=validate(text,ids)
                        if selected:
                            groups.update(selected)
                            break
                        body['input'][0]['content'].append(dict(type='input_text',text=
                           'One validity correction. Preserve content. Fix '+error+'\nYour previous response:\n'+text))
                    if not selected:
                        raise ValueError('DIRECT_FRAGMENT_CORRECTION_EXHAUSTED:'+error)
                html,changes=direct_compose(read(protocol['cases'][PAGE]['shallow']),groups,entry,record,image)
                result=dict(status='rendered',ssim=render(root,html,entry,node),folder=str(root),paint=changes)
            except (ValueError,StopRun,TerminalBatch) as exc:
                result=dict(status='failed',reason=str(exc))
            finally:
                save(root/'RESULT.json',dict(result,replayed=reused,prior_physical=count,remaining_cap=remaining))
                print(model,result,flush=True)
                client.close()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(recover,protocol['models']))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('previous',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('node')
    args=parser.parse_args()
    run(args.previous.resolve(),args.output.resolve(),args.node)


if __name__=='__main__':
    main()
