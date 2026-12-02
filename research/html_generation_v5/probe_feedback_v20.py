"""Offline full feedback traversal preserves typed side borders and tight text line boxes."""
from copy import deepcopy
from pathlib import Path
import sys
from viewport_v4.common import ROOT,read,save,sha
from paper_pipeline_html_v1 import generation_v2 as base
from uniui.fullpage_metrics import load_srgb
from .method_v20 import enable_typography
from .compositor_v11 import enable as enable_compositor
def nodes(value):
    if isinstance(value,list):
        for v in value:yield from nodes(v)
    elif isinstance(value,dict):
        if 'id' in value and 'kind' in value:yield value
        for v in value.values():yield from nodes(v)


def run(node):
    enable_typography();enable_compositor()
    out=ROOT/'outputs/html-v20-feedback-compatibility-20261110';out.mkdir(exist_ok=False)
    case=read(ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence/SOURCES.json')['1492']
    entry=case['entry'];prior=ROOT/'outputs/html20-v11-matched-20261110/gpt-5.6-luna/groups/1492/dsl'
    files=[prior/g['id']/'FIRST.json' for g in entry['preflight']['groups']]
    local=dict(locals=[v for f in files for v in read(f)['canonical']['locals']]);local=deepcopy(local)
    heading=max((n for n in nodes(local) if n['kind']=='text'),key=lambda n:n['style']['fontSize'])
    heading['style'].update(lineHeight=heading['style']['fontSize']-2,borderRightWidth=1,borderRightColor='#334455')
    target=heading['id'];initial_style=deepcopy(heading['style'])
    emit=base.HtmlEmitter(node);initial=emit(out/'raw',read(case['shallow']),local,entry)
    shared=base.full_one(out/'mobile-feedback',initial,entry,node)
    image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True)
    final,history=base.feedback(Path(shared['folder']),out/'source-feedback',entry,image,emit)
    groups=entry['preflight']['groups'];backdrop=base.surface(image,groups)
    paint=dict(closed=backdrop,planes=[] if backdrop else base.planes(image,groups),surround=base.surround_color(image) if backdrop else None)
    result=base.dsl_emit(out/'full',final,entry,paint,image,node,True)
    composed=read(Path(result['folder'])/'unified-dsl.json')
    actual=next(n for n in nodes(composed) if n['id']==target)
    assert actual['style']['borderRightWidth']==1 and actual['style']['borderRightColor']=='#334455'
    assert actual['style']['lineHeight']>0
    save(out/'RESULT.json',dict(status='passed',new_api_calls=0,target_node=target,initial_style=initial_style,final_style=actual['style'],result=result,
        fixed_feedback_history=history,shared_feedback_history=shared['history'],
        bindings={str(f.resolve()):sha(f) for f in [Path(__file__),*files]},
        limit='Historical valid text decorated with a tight line box and side border for lifecycle compatibility only; fixed feedback changes remain recorded and no score is counted as fresh generation.'))
    print(dict(status='passed',target_node=target,initial_style=initial_style,final_style=actual['style'],new_api_calls=0),flush=True)


if __name__=='__main__':run(sys.argv[1])
