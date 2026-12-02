"""Offline full feedback traversal preserves typed inline runs."""
from copy import deepcopy
from pathlib import Path
import sys
from viewport_v4.common import ROOT,read,save,sha
from paper_pipeline_html_v1 import generation_v2 as base
from uniui.fullpage_metrics import load_srgb
from .method_v19 import enable_typography
from .compositor_v11 import enable as enable_compositor
from .rich_text_v19 import nodes


def run(node):
    enable_typography();enable_compositor()
    out=ROOT/'outputs/html-v19-feedback-compatibility-20261110';out.mkdir(exist_ok=False)
    case=read(ROOT/'outputs/html20-v6-inputs-20261110/generation-evidence/SOURCES.json')['1492']
    entry=case['entry'];prior=ROOT/'outputs/html20-v11-matched-20261110/gpt-5.6-luna/groups/1492/dsl'
    files=[prior/g['id']/'FIRST.json' for g in entry['preflight']['groups']]
    local=dict(locals=[v for f in files for v in read(f)['canonical']['locals']]);local=deepcopy(local)
    runs={}
    for n in nodes(local):
        if n['kind']=='text':n['runs']=[dict(text=n['text'],style={})];runs[n['id']]=n['runs']
    emit=base.HtmlEmitter(node);initial=emit(out/'raw',read(case['shallow']),local,entry)
    shared=base.full_one(out/'mobile-feedback',initial,entry,node)
    image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True)
    final,history=base.feedback(Path(shared['folder']),out/'source-feedback',entry,image,emit)
    groups=entry['preflight']['groups'];backdrop=base.surface(image,groups)
    paint=dict(closed=backdrop,planes=[] if backdrop else base.planes(image,groups),surround=base.surround_color(image) if backdrop else None)
    result=base.dsl_emit(out/'full',final,entry,paint,image,node,True)
    composed=read(Path(result['folder'])/'unified-dsl.json')
    actual={n['id']:n['runs'] for n in nodes(composed) if 'runs' in n}
    assert actual==runs,'FIXED_FEEDBACK_CHANGED_INLINE_CONTENT'
    save(out/'RESULT.json',dict(status='passed',new_api_calls=0,paragraphs_preserved=len(runs),result=result,
        fixed_feedback_history=history,shared_feedback_history=shared['history'],
        bindings={str(f.resolve()):sha(f) for f in [Path(__file__),*files]},
        limit='Historical valid text decorated with one inherited run for lifecycle compatibility only; no score counted as fresh generation.'))
    print(dict(status='passed',paragraphs_preserved=len(runs),new_api_calls=0),flush=True)


if __name__=='__main__':run(sys.argv[1])
