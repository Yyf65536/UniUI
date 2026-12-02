"""Replay closed probe44 responses through stage7; no client/network requests."""
from pathlib import Path
from viewport_v4.common import ROOT,read,sha,now
from .offline_branch_capacity46 import save
from .probe_stage_v7 import stage
from .producer_v14 import PREFIX

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
D=OUT/'offline-source-brackets50-local-recovery1'
PROBE=OUT/'openai-source-advance-probe44'


def run():
    dest=D/'stage7-replay';dest.mkdir(exist_ok=False)
    sources=read(PROBE/'SOURCES.json');bindings=read(PROBE/'FREEZE.json')
    assert all(sha(f)==h for f,h in bindings.items())
    inputs={str(p):sha(p) for p in [Path(__file__),ROOT/'research/viewport_v8/probe_stage_v7.py',
        ROOT/'research/viewport_v8/producer_v14.py',D/'AUDIT_REPORT.json']}
    inputs.update({str(D/(p+'.json')):sha(D/(p+'.json')) for p in ('373','21')})
    checks=[]
    for page in ('373','21'):
        entry=sources[page];groups=entry['preflight']['groups'];original=PROBE/('page-'+page)
        folder=dest/('page-'+page);folder.mkdir();sh=read(original/'shallow.json')
        for kind,size in [('shallow',12),('local',3)]:
            for index,offset in enumerate(range(0,len(groups),size),1):
                chunk=groups[offset:offset+size];prior=original/f'{kind}-{index:02d}'
                expected=read(prior/'ACCEPTED.json');assert expected['attempt']==1
                assert expected['group_ids']==[g['id'] for g in chunk]
                response=(prior/'v1.txt').read_text();calls=[]
                class SavedResponse:
                    def call(self,name,body,images):
                        assert not calls,'NO_EXTRA_REPLAY_ATTEMPT'
                        assert body['model']=='gpt-5.6-terra' and name==f'p{page}-{kind}{index}-v1'
                        texts=[b['text'] for i in body['input'] for b in i['content'] if b['type']=='input_text']
                        assert sum(PREFIX in t for t in texts)==int(kind=='local')
                        calls.append(name)
                        return response,{}
                ids={g['id'] for g in chunk};sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids]) if kind=='local' else None
                images=[('canonical application viewport',Path(entry['receipt']['reference']))]
                if kind=='local':images += [(g['id']+' canonical crop',original/'crops'/(g['id']+'.png')) for g in chunk]
                value,receipt=stage(SavedResponse(),folder,page,kind,index,entry,chunk,images,sub,
                                    model='gpt-5.6-terra',source_advances=read(D/(page+'.json')))
                assert value==expected['canonical'] and receipt==expected and len(calls)==1
                checks.append({'page':page,'stage':prior.name,'canonical_exact':True,'acceptance_metadata_exact':True,
                               'saved_response_sha256':sha(prior/'v1.txt'),'new_api_calls':0})
    assert len(checks)==9 and all(sha(f)==h for f,h in inputs.items()) and all(sha(f)==h for f,h in bindings.items())
    save(D/'STAGE_REPLAY_AUDIT.json',{'created':now(),'exact_saved_canonical_stages':9,'checks':checks,
        'new_api_calls':0,'new_model_outputs':0,'new_success_rate':None,'bindings':inputs,
        'limits':'Transport and validator equivalence on saved outputs only; not evidence of new model behavior.'})
    print({'exact_saved_canonical_stages':9,'new_api_calls':0})


if __name__=='__main__':run()
