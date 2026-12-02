"""Shared offline full/ablation path, holding generated DSL fixed.

This is a prospective pipeline version, not a rewrite of any historical run.
No API calls, score-based branch selection, or direct-RN-to-DSL conversion.
"""
from pathlib import Path
from viewport_v4.common import read,save,sha,now
from viewport_v4.contracts import check_local
from viewport_v6.pipeline import emit_checked
from .source_layout import repair as source_orientation
from .divider_axis import repair as divider_orientation
from .divider_partition import repair as divider_partition
from .wrapping_spacing import repair as wrapping
from .feedback_v4 import replay as remaining_feedback

ARMS=('full','minus_orientation','minus_feedback','raw')


def run(initial,dest,entry,arms=ARMS):
    initial=Path(initial);dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    assert len(arms)==len(set(arms)) and set(arms)<=set(ARMS)
    binding={str(initial/name):sha(initial/name) for name in ['local.json','shallow.json','STRONG_GATE.json','render/GeneratedScreen.json']}
    save(dest/'INPUT_BINDING.json',binding)
    save(dest/'PROTOCOL.json',{'created':now(),'new_api_calls':0,'arms':list(arms),'same_generated_DSL':True,
        'scope':'offline pipeline/ablation verification, not a new first-generation or formal20 sample',
        'orientation_module':'source OCR orientation, full-width divider orientation, trailing full-width divider partition',
        'feedback_module':'source-supported wrapping cause, minimum tracks, axis spacing, source gutters, transparent blank-track reservation',
        'selection':'fixed sequence, no scores used for candidate selection',
        'direct_RN_uses_common_evaluator_but_never_this_DSL_compiler':True})
    rows=[]
    # Identical arms may share artifacts only when their exact method switches
    # are equivalent for this input. No comparison of visual scores is made.
    oriented=initial;sh=read(initial/'shallow.json');local=read(initial/'local.json')
    sh2,loc2,proof=source_orientation(sh,local,entry)
    sh2,loc2,divider=divider_orientation(sh2,loc2,entry)
    sh2,loc2,partition=divider_partition(sh2,loc2,entry)
    save(dest/'SOURCE_ORIENTATION.json',proof);save(dest/'DIVIDER_ORIENTATION.json',divider)
    save(dest/'DIVIDER_PARTITION.json',partition)
    if sh2!=sh or loc2!=local:
        checked=check_local(loc2,sh2,entry['preflight']['groups']);assert checked['valid'],checked['issues']
        oriented=dest/'oriented';emit_checked(oriented,sh2,loc2,entry['preflight'])
    feedback_results={}
    for arm in arms:
        apply_orientation=arm in ('full','minus_feedback')
        apply_feedback=arm in ('full','minus_orientation')
        frame=oriented if apply_orientation else initial
        if apply_feedback:
            # This cache key denotes exact input artifacts, not score equality.
            key=(sha(frame/'shallow.json'),sha(frame/'local.json'))
            if key in feedback_results:frame=feedback_results[key]
            else:
                target=dest/arm;target.mkdir()
                before=read(frame/'local.json');gate=read(frame/'STRONG_GATE.json')
                revised,wrap=wrapping(before,entry,read(frame/'render/GeneratedScreen.json'),gate)
                save(target/'WRAPPING.json',wrap)
                if wrap['changes']:
                    wrapped=target/'wrapping';emit_checked(wrapped,read(frame/'shallow.json'),revised,entry['preflight']);frame=wrapped
                frame,_=remaining_feedback(frame,target/'remaining-feedback',entry)
                feedback_results[key]=frame
        result=read(frame/'STRONG_GATE.json')
        rows.append({'arm':arm,'final_folder':str(frame),'geometry_pass':result['geometry_check_passed'],
            'orientation_enabled':apply_orientation,'feedback_enabled':apply_feedback,
            'new_api_calls':0,'first_generation':False,'visual_acceptance':None})
    assert all(sha(p)==h for p,h in binding.items())
    save(dest/'RESULTS.json',{'rows':rows,'same_input_binding':True,'input_unchanged':True,
        'no_model_pooling':True,'causal_effect_of_removing_module_during_generation_not_established':True})
    return rows
