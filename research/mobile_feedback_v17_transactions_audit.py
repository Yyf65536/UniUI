"""Replay every retained/rejected saved model-target transaction, without API."""
import sys
from pathlib import Path
from viewport_v4.common import read,save,sha,now
from mobile_feedback_v17.guard import validate
from mobile_feedback_v17.pipeline import compile_checked
from mobile_feedback_v2_format.feedback import apply_patch,runtime_accept


def run(root):
    sources=read(root/'SOURCES.json');checked=0;accepted=0;pages=0
    for page in map(str,range(1,21)):
        d=root/'pages'/page/'legacy-transactions'
        if not (d/'RESULT.json').exists():continue
        r=read(d/'RESULT.json');prefix=r['prefix'];entry=sources[page]
        audit=root/'transaction-audit'/page
        candidate=Path(prefix['candidate']);initial=Path(prefix['input'])
        assert validate(initial,candidate,entry,audit/'prefix')==prefix
        current=Path(prefix['folder']);patch=Path(r['saved_model_response'])
        if r['reason']=='SINGLE_RESPONSE_TARGET_TRANSACTIONS':
            raw=read(patch/'PATCH.json')['value'];diagnostic=read(patch/'TARGETS.json')
            apply_patch(read(candidate/'local.json'),raw,diagnostic)
            expected=[t['node'] for t in diagnostic['targets'] if any(op['node']==t['node'] for op in raw['patches'])]
            assert [s['target'] for s in r['steps']]==expected
            for i,step in enumerate(r['steps'],1):
                assert Path(step['input'])==current
                value=dict(patches=[op for op in raw['patches'] if op['node']==step['target']])
                assert value==step['patch']
                revised=apply_patch(read(current/'local.json'),value,diagnostic)
                target=Path(step['candidate']);sh=read(current/'shallow.json')
                assert read(target/'local.json')==revised and read(target/'shallow.json')==sh
                assert compile_checked(sh,revised,entry)[1]==(target/'GeneratedScreen.tsx').read_text()
                capture=read(target/'render/GeneratedScreen.json');assert capture['typechecked'] and not capture['pageErrors']
                good,reason=runtime_accept(read(current/'render/GeneratedScreen.json'),capture,
                    read(current/'STRONG_GATE.json'),read(target/'STRONG_GATE.json'),diagnostic,value)
                if good:
                    guarded=validate(current,target,entry,audit/('guard-'+str(i)))
                    assert guarded==step['guard'];good=guarded['accepted']
                    reason='ORIGINAL_AND_SYMMETRIC_GUARDS_PASS' if good else 'SYMMETRIC_GUARD_REJECTED'
                else:assert step['guard'] is None
                assert (good,reason)==(step['accepted'],step['reason']);checked+=1
                if good:current=target;accepted+=1
        else:assert not r['steps']
        assert str(current)==r['folder'];pages+=1
    result=dict(passed=True,pages=pages,target_candidates=checked,target_accepted=accepted,new_api_calls=0,
        source_hashes_verified_elsewhere=True,script_sha256=sha(__file__),created=now())
    save(root/'TRANSACTION_AUDIT.json',result);print(result)


if __name__=='__main__':run(Path(sys.argv[1]).resolve())
