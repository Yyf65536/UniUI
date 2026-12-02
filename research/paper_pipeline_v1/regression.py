"""Offline historical-response replay. This is not a new model experiment."""
import json
import re
import socket
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v3_live.client import TerminalBatch
from viewport_v8.producer_v14 import request as old_request, PREFIX
from viewport_v8.producer_v9 import request as old9_request
from viewport_v5 import run as legacy_config
from .pipeline import generate_page, compile_checked, adapt
from .requests import request, direct_request, official_body, legacy_messages
from .policy import MODELS

O = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD = O/'fixed20-within-model-study-18-inputbinding1'
S59 = O/'model-extension59-20261107'
CACHE = O/'offline-source-brackets50-local-recovery1'
ROOTS = {
    'glm-5.3-flash': OLD/'glm-5.3-flash',
    'deepseek-v4.1-flash': OLD/'deepseek-v4.1-flash',
    'gpt-5.6-terra': O/'terra-fixed20-within-model58-http503-recovery1',
    'gpt-5.6-luna': S59/'gpt-5.6-luna',
    'gpt-6.1-terra': S59/'gpt-6.1-terra',
}


def no_network(*args, **kwargs):
    raise AssertionError('NETWORK_DISABLED_IN_OFFLINE_REGRESSION')


class SavedClient:
    def __init__(self, source, model):
        self.source, self.model, self.records = source, model, []

    def call(self, name, body, bindings):
        match = re.fullmatch(r'p(.+)-(shallow|local)(\d+)-v([12])', name)
        assert match
        page, kind, index, attempt = match.groups()
        assert body['model'] == self.model
        official = official_body(body)
        legacy = legacy_messages(body)
        converted = [{'role':m['role'],'content':[{'text':b['text']} if b['type']=='input_text'
                     else {'image':b['image_url']} for b in m['content']]} for m in official['input']]
        assert converted == legacy, 'PROVIDER_PROMPT_DRIFT'
        if kind == 'local':
            assert sum(PREFIX in b.get('text','') for b in body['input'][0]['content']) == 1
        path = self.source/f'{kind}-{int(index):02d}'/f'v{attempt}.txt'
        if not path.exists():
            result = read(self.source/'RESULT.json') if (self.source/'RESULT.json').exists() else {}
            if result.get('status') == 'terminal_generation_failure' and result.get('error') == 'PHYSICAL_CAP':
                raise TerminalBatch('HISTORICAL_PHYSICAL_CAP_PRESERVED')
            raise AssertionError('HISTORICAL_RESPONSE_UNAVAILABLE:' + str(path))
        self.records.append(dict(stage=name, source=str(path), sha256=sha(path),
                                 transport_text_image_parity=True, request_sent=False))
        return path.read_text(), {}


def verify_history():
    manifests = [OLD/'FREEZE.json',CACHE/'FREEZE.json',S59/'CLOSURE_HASHES.json',
        O/'paper-feedback-v6-within-model54/CLOSURE_HASHES.json',O/'paper-delivery55/CLOSURE_HASHES.json',
        O/'terra-fixed20-within-model58-http503-recovery1/CLOSURE_HASHES.json',
        ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']
    result = []
    for p in manifests:
        data = read(p);bindings = data.get('bindings',data)
        assert all(sha(n)==h for n,h in bindings.items()),str(p)
        result.append(dict(manifest=str(p),sha256=sha(p),bound_files=len(bindings)))
    return result


def run(destination, previous=None):
    destination = Path(destination)
    destination.mkdir(parents=True,exist_ok=False)
    socket.create_connection = no_network
    socket.socket.connect = no_network
    history = verify_history()
    save(destination/'HISTORICAL_HASHES.before.json',history)
    sources = read(OLD/'SOURCES.json');pages = read(OLD/'PROTOCOL.json')['pages']
    rows, prompt_checks = [], []
    for model,root in ROOTS.items():
        for page in pages:
            entry = sources[page];evidence = read(CACHE/(page+'.json'))
            source = root/'full'/('page-'+page)
            earlier = Path(previous)/model/('page-'+page) if previous else None
            if earlier and (earlier/'REPLAY_RECEIPT.json').exists():
                receipt = read(earlier/'REPLAY_RECEIPT.json')
                assert receipt['new_api_calls'] == 0
                for record in receipt['records']:
                    assert sha(record['source']) == record['sha256']
                if receipt.get('compile_bytes_identical'):
                    historical = source if (source/'local.json').exists() else source/'first-renderable'
                    assert read(earlier/'local.json')==read(historical/'local.json')
                    assert read(earlier/'shallow.json')==read(historical/'shallow.json')
                    code=compile_checked(read(earlier/'shallow.json'),read(earlier/'local.json'),entry)[1]
                    assert code==(historical/'GeneratedScreen.tsx').read_text()==(earlier/'GeneratedScreen.tsx').read_text()
                else:
                    assert not (source/'local.json').exists() and not (source/'first-renderable/local.json').exists()
                row={k:v for k,v in receipt.items() if k not in ('records','new_api_calls','new_model_success_rate','new_render_performed')}
                row['reused_offline_receipt']=str(earlier/'REPLAY_RECEIPT.json')
                rows.append(row)
                continue
            client = SavedClient(source,model)
            target = destination/model/('page-'+page)
            try:
                generated = generate_page(client,model,page,entry,evidence,target)
                historical = source if (source/'local.json').exists() else source/'first-renderable'
                assert read(target/'shallow.json')==read(historical/'shallow.json'),'SHALLOW_DRIFT'
                assert read(target/'local.json')==read(historical/'local.json'),'CANONICAL_DRIFT'
                assert (target/'GeneratedScreen.tsx').read_bytes()==(historical/'GeneratedScreen.tsx').read_bytes(),'COMPILER_DRIFT'
                for accepted in target.glob('*/ACCEPTED.json'):
                    assert read(accepted)==read(source/accepted.parent.name/'ACCEPTED.json'),'ACCEPTANCE_DRIFT'
                s,l,proof=adapt(read(target/'shallow.json'),read(target/'local.json'),entry)
                save(target/'ADAPTATION_CHECK.json',dict(shallow=s,local=l,proof=proof))
                row=dict(model=model,page=page,status='historical_generation_replayed_identically',
                         first=generated['all_stages_first'],corrections=generated['structural_corrections'],
                         compile_bytes_identical=True,canonical_identical=True)
            except TerminalBatch as exc:
                assert not (source/'local.json').exists() and not (source/'first-renderable/local.json').exists()
                row=dict(model=model,page=page,status='historical_terminal_failure_preserved',error=str(exc))
            row['saved_responses']=len(client.records)
            save(target/'REPLAY_RECEIPT.json',dict(row,records=client.records,new_api_calls=0,
                 new_model_success_rate=None,new_render_performed=False))
            rows.append(row)
            save(destination/'PROGRESS.json',dict(status='running',rows=rows,new_api_calls=0))
            print(model,page,row['status'],flush=True)
    # New request parity: same source and saved shallow for every model. No provider is contacted.
    for page in pages:
        entry=sources[page];groups=entry['preflight']['groups'];evidence=read(CACHE/(page+'.json'))
        source=S59/'gpt-5.6-luna/full'/('page-'+page)
        shallow=read(source/'shallow.json');chunk=groups[:3];ids={g['id'] for g in chunk}
        sub=dict(shallow,groups=[g for g in shallow['groups'] if g['id'] in ids])
        images=[('canonical application viewport',Path(entry['receipt']['reference']))]+[
            (g['id']+' canonical crop',source/'crops'/(g['id']+'.png')) for g in chunk]
        first=None
        for model in MODELS:
            body,bindings=request(model,'local',entry,chunk,images,sub,source_advances=evidence)
            original,old_bindings=old_request(model,'local',entry,chunk,images,sub,source_advances=evidence)
            assert body==original and bindings==old_bindings,'INITIAL_PRODUCER14_PARITY'
            schema9=old9_request(model,'local',entry,chunk,images,sub)[0]['text']['format']['schema']
            assert body['text']['format']['schema']==schema9,'SCHEMA_RELAXATION'
            normalized=deepcopy(body);normalized['model']='MODEL'
            if first is None:first=normalized
            else:assert normalized==first,'MODEL_SPECIFIC_METHOD'
            repair={'previous_output':'{','errors':[{'code':'JSON_PARSE','path':'/','expected':'JSON','actual':'{'}]}
            revised,_=request(model,'local',entry,chunk,images,sub,repair=repair,source_advances=evidence)
            get=lambda b:next(x['text'] for x in b['input'][0]['content'] if PREFIX in x.get('text',''))
            assert get(revised)==get(body),'CORRECTION_LOST_SOURCE_EVIDENCE'
            prompt_checks.append(dict(model=model,page=page,initial_matches_producer14=True,
                schema_matches_producer9=True,correction_keeps_exact_source_brackets=True,
                same_method_for_all_models=True,request_sent=False))
    assert verify_history()==history,'HISTORICAL_FILE_MUTATION'
    save(destination/'PROMPT_PARITY.json',prompt_checks)
    save(destination/'RESULT.json',dict(created=now(),rows=rows,
        counts={m:dict(Counter(r['status'] for r in rows if r['model']==m)) for m in ROOTS},
        saved_responses=sum(r['saved_responses'] for r in rows),prompt_checks=len(prompt_checks),
        historical_hashes=history,new_api_calls=0,new_model_success_rate=None,
        scope='Offline replay of old responses, not fresh generation under the new prompt.',
        new_render_performed=False,old_protocol_scores_unchanged=True))
    save(destination/'PROGRESS.json',dict(status='complete',rows=rows,new_api_calls=0))


if __name__=='__main__': run(sys.argv[1],sys.argv[2] if len(sys.argv)>2 else None)
