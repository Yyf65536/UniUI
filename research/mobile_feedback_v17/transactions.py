"""One model response, disjoint target transactions, unchanged hard contracts.

No requests, rerolls, image scores or leaf edits. A rejected target does not
discard an independent safe edit in the same model response.
"""
from pathlib import Path
from viewport_v4.common import read,save
from mobile_feedback_v2_format.feedback import apply_patch,runtime_accept
from .guard import validate


def replay(initial,deterministic,patch_dir,dest,entry,emitter):
    initial,deterministic,patch_dir,dest=map(Path,(initial,deterministic,patch_dir,dest))
    dest.mkdir(parents=True,exist_ok=False)
    prefix=validate(initial,deterministic,entry,dest/'prefix-guard')
    current=Path(prefix['folder']);steps=[]
    if not prefix['accepted']:
        reason='MODEL_INPUT_CHANGED_AFTER_PREFIX_REJECTION'
    elif not (patch_dir/'PATCH.json').exists():
        reason='NO_MODEL_PATCH'
    else:
        raw=read(patch_dir/'PATCH.json');diagnostic=read(patch_dir/'TARGETS.json')
        try:
            if raw['parse_errors']:raise ValueError('PATCH_JSON_PARSE')
            # Validate the complete one-shot response before splitting it.
            apply_patch(read(deterministic/'local.json'),raw['value'],diagnostic)
        except (ValueError,AssertionError) as exc:
            reason='ORIGINAL_PATCH_CONTRACT_REJECTED:'+str(exc)
        else:
            reason='SINGLE_RESPONSE_TARGET_TRANSACTIONS'
            for target in diagnostic['targets']:
                ops=[op for op in raw['value']['patches'] if op['node']==target['node']]
                if not ops:continue
                index=len(steps)+1;folder=dest/('target-'+str(index));value=dict(patches=ops)
                local=apply_patch(read(current/'local.json'),value,diagnostic)
                before=current
                emitter(folder,read(current/'shallow.json'),local,entry)
                good,why=runtime_accept(read(current/'render/GeneratedScreen.json'),read(folder/'render/GeneratedScreen.json'),
                    read(current/'STRONG_GATE.json'),read(folder/'STRONG_GATE.json'),diagnostic,value)
                guarded=None
                if good:
                    guarded=validate(current,folder,entry,dest/('guard-'+str(index)))
                    good=guarded['accepted'];why='ORIGINAL_AND_SYMMETRIC_GUARDS_PASS' if good else 'SYMMETRIC_GUARD_REJECTED'
                if good:current=folder
                steps.append(dict(target=target['node'],input=str(before),candidate=str(folder),patch=value,
                    accepted=good,reason=why,guard=guarded))
                save(dest/('target-'+str(index)+'-DECISION.json'),steps[-1])
    save(dest/'RESULT.json',dict(folder=str(current),prefix=prefix,steps=steps,reason=reason,
        saved_model_response=str(patch_dir),new_api_calls=0,image_scores_used=False))
    return current
