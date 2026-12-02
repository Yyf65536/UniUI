"""Replay a real rejected stage offline; never invokes a model client."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v3.errors import parse_json
from viewport_v3_live.client import TerminalBatch
from . import probe_stage_v4 as stage
from .producer_v9 import request
from .correction_context_v1 import build

N=ROOT/'outputs/viewport-v8-repair-ablation-20261105/fixed20-within-model-study-18-inputbinding1'
B=N.parent/'offline-correction-context24'


def run():
    B.mkdir(exist_ok=False)
    def deny(*args,**kwargs):raise RuntimeError('OFFLINE_NETWORK_FORBIDDEN')
    socket.create_connection=deny;socket.socket.connect=deny
    original=N/'glm-5.3-flash/full/page-354'
    bound=[p for p in original.rglob('*') if p.is_file()]
    oldrequest=N/'glm-5.3-flash/full/calls/073-p354-local2-v2-28318249.request.json'
    bound+=[oldrequest,N/'FREEZE.json',N/'PROTOCOL.json',N/'SOURCES.json']
    hashes={str(p):sha(p) for p in bound}
    entry=read(N/'SOURCES.json')['354'];chunk=entry['preflight']['groups'][3:6]
    shallow=read(original/'shallow.json');ids={g['id'] for g in chunk}
    shallow=dict(shallow,groups=[g for g in shallow['groups'] if g['id'] in ids])
    images=[('canonical application viewport',Path(entry['receipt']['reference']))]
    images += [(g['id']+' canonical crop',original/'crops'/(g['id']+'.png')) for g in chunk]
    texts=[(original/'local-02'/f'v{i}.txt').read_text() for i in (1,2)]
    value,errors=parse_json(texts[0],'local')
    assert value is None and errors[0]['code']=='JSON_DUPLICATE_KEY'
    fixed=build(texts[0],value,errors)
    legacy={'previous_output':value,'errors':errors}
    before,im_before=request('glm-5.3-flash','local',entry,chunk,images,shallow,None,legacy)
    after,im_after=request('glm-5.3-flash','local',entry,chunk,images,shallow,None,fixed)
    def correction(body):
        return next(x for x in body['input'][0]['content'] if x['type']=='input_text' and x['text'].startswith('One structural correction'))
    a,b=correction(before),correction(after)
    assert a['text'] in read(oldrequest)['prompt']
    payload=json.loads(b['text'].split('\n',1)[1])
    assert payload['previous_output']==texts[0] and payload['errors']==errors
    restored=deepcopy(after);correction(restored)['text']=a['text']
    assert restored==before and im_before==im_after
    calls=[]
    class Client:
        def call(self,name,body,bindings):
            calls.append(name)
            if len(calls)==2:assert correction(body)['text']==b['text']
            return texts[len(calls)-1],{}
    previous_model=stage.engine.MODEL;stage.engine.MODEL='glm-5.3-flash'
    try:
        try:stage.stage(Client(),B,'354','local',2,entry,chunk,images,shallow)
        except TerminalBatch as error:terminal=str(error)
        else:raise AssertionError('Saved second response must remain invalid')
    finally:stage.engine.MODEL=previous_model
    assert len(calls)==2
    actual=read(B/'local-02/v2.DIAGNOSTICS.json')
    expected=read(original/'local-02/v2.DIAGNOSTICS.json')
    assert actual==expected and not actual['pipeline_valid']
    frozen=read(N/'FREEZE.json');assert all(sha(p)==h for p,h in frozen.items())
    assert all(sha(p)==h for p,h in hashes.items())
    save(B/'CORRECTION_PAYLOAD.json',payload)
    result={'created':now(),'status':'offline_context_fix_verified_not_online_validated',
        'page':'354','model':'glm-5.3-flash','new_api_calls':0,'saved_outputs_replayed':2,
        'same_saved_second_output_still_rejected':True,'terminal':terminal,
        'previous_raw_utf8_bytes':len(texts[0].encode()),
        'previous_raw_sha256':hashlib.sha256(texts[0].encode()).hexdigest(),
        'legacy_previous_output':None,'fixed_previous_output_exact':True,
        'only_correction_text_changed':True,'schema_images_caps_unchanged':True,
        'validator_diagnostics_exactly_equal_to_historical':True,
        'replayed_final_issues':[{'code':e['code'],'path':e['path']} for e in actual['issues']],
        'frozen_files_verified':len(frozen),'history_bindings':hashes,
        'implementation_bindings':{str(p):sha(p) for p in [Path(__file__),Path(stage.__file__),Path(__file__).parent/'correction_context_v1.py']},
        'limits':['Offline replay does not predict a fresh model response.',
                  'No additional correction, length retry, constraint relaxation or historical score change.',
                  'Context restoration adds input tokens; online latency, output length and success effect remain unmeasured.',
                  'Live frozen study is unchanged; fix is prospective only.']}
    save(B/'AUDIT_REPORT.json',result)
    print({k:result[k] for k in ['status','new_api_calls','previous_raw_utf8_bytes','frozen_files_verified','replayed_final_issues']})


if __name__=='__main__':run()
