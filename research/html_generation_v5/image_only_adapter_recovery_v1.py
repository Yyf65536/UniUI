"""Recover three zero-request DeepSeek cells; keep prior six outputs unchanged."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
import fcntl,json,sys
from viewport_v4.common import ROOT,read,save,sha
from viewport_v3_live.client import StopRun,TerminalBatch
from paper_pipeline_v1.clients import ScopedClient
from paper_pipeline_v1.requests import legacy_messages,official_body
from .clients_v20 import LegacyClient
from .image_only_baseline_v1 import OUT as OLD,PAGES,MODELS,CAPS,request,decode,render

OUT=ROOT/'outputs/html20-image-only-adapter-recovery-20261110'


def main(node):
    assert not OUT.exists();OUT.mkdir()
    original=OLD/'PROTOCOL.json';p=read(original);sources=read(p['sources_for_evaluation_only'])
    assert all(sha(f)==h for f,h in p['input_bindings'].items())
    checks=[];prior_failures=[]
    for page in PAGES:
        f=OLD/'deepseek-v4.1-flash'/f'page-{page}/RESULT.json';v=read(f)
        assert v['physical_calls']==0 and v['reason']=='ValueError:REQUEST_SETTINGS_OUTSIDE_RELEASE'
        assert not (f.parent/'requests.jsonl').exists();prior_failures.append(dict(file=str(f),sha256=sha(f),result=v))
        for model in MODELS:
            body,images=request(model,Path(sources[page]['receipt']['reference']),sources[page]['receipt']['canvas'])
            before=json.loads(json.dumps(body));body['max_output_tokens']=16384
            wire=official_body(body) if model.startswith('gpt-') else legacy_messages(body)
            assert body['input']==before['input'] and body['text']==before['text']
            checks.append(dict(model=model,page=page,transport_translation_passed=True,image_count=len(images),
                internal_release_envelope_cap=16384,actual_wire_output_cap=CAPS[model],prompt_images_schema_unchanged=True))
    save(OUT/'OFFLINE_ADAPTER_PROOF.json',dict(status='passed',new_api_calls=0,checks=checks,
        cause='The legacy semantic-message adapter validates the inherited16384 envelope, while clients_v20 independently sets DeepSeek wire max_tokens32768. Initial baseline passed32768 to the internal envelope and was rejected before any request. Recovery changes only that internal field; intended provider cap, input images, prompt, JSON schema and generation count stay unchanged.',
        prior_zero_request_failures=prior_failures))
    p.update(created_utc=datetime.now(timezone.utc).isoformat(),models=['deepseek-v4.1-flash'],
        authorization_reference=p['authorization_reference']+' Zero-call local adapter recovery; no completed model generation repeated.',
        total_physical_cap=9,recovery_of=str(original),original_zero_request_failures=prior_failures)
    for f in [original,Path(__file__).resolve(),OUT/'OFFLINE_ADAPTER_PROOF.json']:
        p['input_bindings'][str(f)]=sha(f)
    protocol=OUT/'PROTOCOL.json';save(protocol,p);digest=sha(protocol)
    with (OUT/'run.lock').open('a') as runlock:
        fcntl.flock(runlock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def one(page):
            folder=OUT/'deepseek-v4.1-flash'/f'page-{page}';folder.mkdir(parents=True)
            with (folder/'process.lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                raw=LegacyClient(folder,'deepseek-v4.1-flash',3)
                assert raw.raw.max_output_tokens==32768
                client=ScopedClient(raw,lock,protocol,digest,p,'deepseek-v4.1-flash','image_only')
                try:
                    entry=sources[page];body,images=request('deepseek-v4.1-flash',Path(entry['receipt']['reference']),entry['receipt']['canvas'])
                    body['max_output_tokens']=16384
                    text,_=client.call(f'p{page}-imageonly-v1',body,images);(folder/'response.txt').write_text(text)
                    result=render(folder,decode(text),entry,node)
                except Exception as error:
                    result=dict(status='failed',reason=type(error).__name__+':'+str(error))
                finally:events=client.events();client.close()
                result.update(model='deepseek-v4.1-flash',page=page,physical_calls=sum(e['event']=='started' for e in events),logical_calls=len({e['stage'] for e in events if e['event']=='started'}))
                save(folder/'RESULT.json',result);print(page,result['status'],result.get('ssim'),flush=True);return result
        with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(one,PAGES))
        save(OUT/'GENERATION_SUMMARY.json',dict(rows=rows,new_calls=sum(r['physical_calls'] for r in rows),planned=3))


if __name__=='__main__':main(sys.argv[1])
