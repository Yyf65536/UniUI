"""Exact transport roundtrip on all20 histories plus current pilot requests."""
from pathlib import Path
import json,sys
from viewport_v4.common import ROOT,read,save,sha
from .evidence_tables_v22 import encode,unpack,serial
from .method_v22 import build as unpacked_build,enable_typography
from .method_v22_packed import build


def evidence(body):return json.loads(body['input'][0]['content'][0]['text'].split('SHARED_SOURCE_EVIDENCE=',1)[1])


def main():
    out=ROOT/'outputs/html-v22-evidence-tables-20261110';out.mkdir(exist_ok=False)
    inputs=ROOT/'outputs/html20-v22-inputs-20261110';cases=read(inputs/'generation-evidence/SOURCES.json')
    assert unpack(encode(cases))==cases
    fixtures=[{'a':None,'b':{}},{'a':0,'c':[1,None]},{'a':False,'b':{'d':2}}]
    assert unpack(encode(fixtures))==fixtures
    rejected=False
    try:encode({'__records_v22__':None})
    except AssertionError:rejected=True
    assert rejected
    histories=[];bindings={};old=ROOT/'outputs/html20-v11-matched-20261110/gpt-5.6-luna/groups'
    for page,case in cases.items():
        for g in case['entry']['preflight']['groups']:
            file=old/page/'dsl'/g['id']/'requests.jsonl'
            event=next(json.loads(s) for s in file.read_text().splitlines() if json.loads(s)['event']=='started')
            request=Path(event['request_file']);v=read(request)
            plain=next(json.loads(p.split('SHARED_SOURCE_EVIDENCE=',1)[1]) for p in v['prompt'] if 'SHARED_SOURCE_EVIDENCE=' in p)
            packed=encode(plain);assert unpack(packed)==plain
            histories.append(dict(page=page,group=g['id'],original_chars=len(serial(plain)),packed_chars=len(serial(packed))))
            bindings[str(request)]=sha(request)
    enable_typography();current=[]
    for page,gid in [('1492','g04'),('1963','g03'),('2818','g03')]:
        case=cases[page];g=next(g for g in case['entry']['preflight']['groups'] if g['id']==gid);ev=[]
        for arm in ('dsl','html'):
            a,ab,ash=unpacked_build('gpt-5.6-luna',case,g,arm);b,bb,bsh=build('gpt-5.6-luna',case,g,arm)
            assert a['text']==b['text'] and ab==bb and ash==bsh
            assert a['input'][0]['content'][1:]==b['input'][0]['content'][1:]
            assert unpack(evidence(b))==evidence(a)
            for key in ('model','reasoning','max_output_tokens','store'):assert a[key]==b[key]
            current.append(dict(page=page,group=gid,arm=arm,exact_roundtrip=True,
                original_prompt_chars=len(a['input'][0]['content'][0]['text']),packed_prompt_chars=len(b['input'][0]['content'][0]['text'])))
            ev.append(evidence(b))
        assert ev[0]==ev[1]
    for f in [Path(__file__).resolve(),Path(__file__).with_name('evidence_tables_v22.py'),Path(__file__).with_name('method_v22_packed.py'),Path(__file__).with_name('method_v22.py'),inputs/'generation-evidence/SOURCES.json',ROOT/'outputs/html-v22-joint-typography-compatibility-20261110/RESULT.json']:
        bindings[str(f)]=sha(f)
    save(out/'RESULT.json',dict(status='passed',new_api_calls=0,full20_case_roundtrip=True,
        histories=histories,current_paired_requests=current,missing_null_and_nested_cases_preserved=True,
        reserved_keys_rejected=True,output_schema_and_images_unchanged=True,bindings=bindings,
        purpose='Reduce repeated labels/cautions before generation. No values removed, rounded or selected by output quality. Character savings are not model-token/cost estimates or proof of shorter reasoning.'))
    print(dict(status='passed',historical_groups=len(histories),current_requests=len(current),new_api_calls=0))


if __name__=='__main__':main()
