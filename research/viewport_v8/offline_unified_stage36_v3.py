"""Real producer/validator integration with recorded responses; network denied.

Old outputs are responses to old prompts: this verifies plumbing and preserves
acceptance, not the effectiveness of the new prompts on live generation.
"""
from copy import deepcopy
from pathlib import Path
from collections import Counter
import hashlib
import json
import socket
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v3.errors import parse_json
from viewport_v3_live.client import TerminalBatch
from .probe_stage_v5 import stage

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
N=OUT/'fixed20-within-model-study-18-inputbinding1'
D=OUT/'offline-unified-stage36-v3'


def run():
    D.mkdir(exist_ok=False)
    def deny(*args,**kwargs):raise RuntimeError('OFFLINE_NETWORK_FORBIDDEN')
    socket.create_connection=deny;socket.socket.connect=deny
    frozen=read(N/'FREEZE.json');assert all(sha(p)==h for p,h in frozen.items())
    sources=read(N/'SOURCES.json');protocol=read(N/'PROTOCOL.json')
    bindings={str(p):sha(p) for p in [Path(__file__),N/'SOURCES.json',N/'PROTOCOL.json',
        ROOT/'research/viewport_v8/probe_stage_v5.py',ROOT/'research/viewport_v8/producer_v10.py',
        ROOT/'research/viewport_v8/wire_contract_guide_v1.py',ROOT/'research/viewport_v8/correction_context_v1.py']}
    rows=[]
    for model in protocol['models']:
        for page in protocol['pages']:
            original=N/model/'full'/('page-'+page);entry=sources[page]
            groups=entry['preflight']['groups'];dest=D/model/('page-'+page);dest.mkdir(parents=True)
            for kind,size in [('shallow',12),('local',3)]:
                for i in range(1,(len(groups)+size-1)//size+1):
                    old=original/f'{kind}-{i:02d}';chunk=groups[(i-1)*size:i*size]
                    texts=sorted(old.glob('v*.txt'))
                    if not texts:
                        rows.append({'model':model,'page':page,'kind':kind,'index':i,'status':'no_saved_response','replayed_responses':0});continue
                    assert [p.name for p in texts] in (['v1.txt'],['v1.txt','v2.txt'])
                    inputs=list(texts)+sorted(old.glob('v*.DIAGNOSTICS.json'))
                    if (old/'ACCEPTED.json').exists(): inputs.append(old/'ACCEPTED.json')
                    images=[('canonical application viewport',Path(entry['receipt']['reference']))]
                    sh=None;background=None
                    if kind=='local':
                        inputs.append(original/'shallow.json');whole=read(original/'shallow.json')
                        ids={g['id'] for g in chunk};sh=dict(whole,groups=[g for g in whole['groups'] if g['id'] in ids])
                        images += [(g['id']+' canonical crop',original/'crops'/(g['id']+'.png')) for g in chunk]
                    elif i>1:
                        prev=original/f'shallow-{i-1:02d}'/'ACCEPTED.json';inputs.append(prev)
                        background=read(prev)['canonical']['background']
                    inputs += [p for _,p in images];bindings.update({str(p):sha(p) for p in inputs})
                    calls=[]; boundary_stops=[]
                    class RecordedClient:
                        def call(self,name,body,image_bindings):
                            attempt=len(calls)+1
                            if attempt>len(texts):
                                page_result=original/'RESULT.json'
                                assert read(page_result)['error']=='PHYSICAL_CAP' and len(texts)==1 and attempt==2
                                bindings[str(page_result)]=sha(page_result)
                                boundary_stops.append({'stage':name,'reason':'PHYSICAL_CAP','saved_response':False,
                                                       'simulated_recorded_local_budget_boundary':True})
                                raise TerminalBatch('PHYSICAL_CAP')
                            assert attempt<=len(texts)<=2
                            assert body['model']==model and body['max_output_tokens']==16384
                            blocks=body['input'][0]['content']
                            guides=[b for b in blocks if b['type']=='input_text' and b['text'].startswith('WIRE_CONTRACT_GUIDE=')]
                            assert len(guides)==(kind=='local')
                            correction=[b for b in blocks if b['type']=='input_text' and b['text'].startswith('One structural correction')]
                            assert len(correction)==(attempt==2)
                            restored_raw=False
                            if attempt==2:
                                previous=texts[0].read_text();value,_=parse_json(previous,kind)
                                payload=json.loads(correction[0]['text'].split('\n',1)[1])
                                assert payload['previous_output']==(value if value is not None else previous)
                                restored_raw=value is None
                                expected=deepcopy(read(dest/f'{kind}-{i:02d}'/'v1.DIAGNOSTICS.json')['issues'])
                                for err in expected:
                                    if isinstance(err.get('actual'),(list,dict)):
                                        err['actual_summary']={'type':type(err['actual']).__name__,'size':len(err.pop('actual'))}
                                assert payload['errors']==expected
                            assert all(sha(im['path'])==im['sha256'] for im in image_bindings)
                            calls.append({'stage':name,'model':model,'guide_present':bool(guides),
                                'exact_raw_context_restored':restored_raw,'max_output_tokens':body['max_output_tokens'],
                                'body_sha256':hashlib.sha256(json.dumps(body,sort_keys=True).encode()).hexdigest(),
                                'image_bindings':image_bindings,'response_source':str(texts[attempt-1])})
                            return texts[attempt-1].read_text(),{}
                    terminal=None
                    try: stage(RecordedClient(),dest,page,kind,i,entry,chunk,images,sh,background,model=model)
                    except TerminalBatch as error: terminal=str(error)
                    target=dest/f'{kind}-{i:02d}'
                    assert len(calls)==len(texts)
                    for num in range(1,len(texts)+1):
                        assert read(target/f'v{num}.DIAGNOSTICS.json')==read(old/f'v{num}.DIAGNOSTICS.json'), 'HISTORICAL_VALIDATION_CHANGED'
                        assert (target/f'v{num}.txt').read_bytes()==texts[num-1].read_bytes()
                    if (old/'ACCEPTED.json').exists():
                        assert terminal is None and read(target/'ACCEPTED.json')==read(old/'ACCEPTED.json')
                    else:
                        assert terminal and not (target/'ACCEPTED.json').exists()
                    save(target/'OFFLINE_REPLAY.json',{'calls':calls,'terminal':terminal,'boundary_stops':boundary_stops,'new_api_calls':0,
                        'saved_diagnostics_and_acceptance_unchanged':True,'live_prompt_effect_unmeasured':True})
                    rows.append({'model':model,'page':page,'kind':kind,'index':i,'status':'replayed',
                        'replayed_responses':len(calls),'terminal':terminal,'boundary_stops':boundary_stops,'raw_context_restorations':sum(c['exact_raw_context_restored'] for c in calls)})
    assert len(rows)==178
    assert all(sha(p)==h for p,h in bindings.items());assert all(sha(p)==h for p,h in frozen.items())
    summary={m:{'planned_stages':89,'replayed_stages':sum(r['status']=='replayed' for r in rows if r['model']==m),
        'replayed_responses':sum(r['replayed_responses'] for r in rows if r['model']==m),
        'raw_context_restorations':sum(r.get('raw_context_restorations',0) for r in rows if r['model']==m)} for m in protocol['models']}
    save(D/'RESULTS.json',{'created':now(),'summary':summary,'rows':rows,'bindings':bindings,
        'frozen_hashes_verified':len(frozen),'new_api_calls':0,'new_renders':0,
        'historical_diagnostics_and_acceptance_preserved':True,'guide_and_context_integrated':True,
        'model_identity_explicit_no_global_mutation':True,'maximum_structural_corrections':1,
        'limits':'Recorded outputs from old prompts cannot estimate new-prompt first/final success, cost or latency.'})
    print(summary)


if __name__=='__main__':run()
