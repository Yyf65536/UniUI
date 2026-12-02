"""Fixed prospective feedback sequence, shared across models and offline arms."""
from pathlib import Path
from viewport_v4.common import read,save
from viewport_v6.pipeline import emit_checked
from .feedback_v3 import replay as existing
from .source_tracks import repair as gutters
from .source_blank_tracks import repair as blank_tracks


def replay(source,dest,entry):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    final,result=existing(source,dest/'minimum-axis',entry)
    sh=read(final/'shallow.json');local=read(final/'local.json')
    revised,proof=gutters(sh,local,entry,read(final/'render/GeneratedScreen.json')['diagnostics'])
    save(dest/'GUTTERS.json',proof)
    if proof['changes']:
        final=dest/'source-gutters';result=emit_checked(final,sh,revised,entry['preflight']);local=revised
    revised,blank=blank_tracks(local,entry,read(final/'render/GeneratedScreen.json'),result)
    save(dest/'BLANK_TRACKS.json',blank)
    if blank['changes']:
        final=dest/'source-blank-tracks';result=emit_checked(final,sh,revised,entry['preflight'])
    steps=read(dest/'minimum-axis/RESULT.json')['steps']+[
        {'kind':'source_gutters','changes':proof['changes']},
        {'kind':'source_bound_blank_tracks','changes':blank['changes']}]
    save(dest/'RESULT.json',{'final_folder':str(final),'geometry':result,'steps':steps,
        'new_api_calls':0,'selection':'fixed sequence; no score selection',
        'leaf_styles_actions_assets_content_preserved':True,'source_ownership_unchanged':True})
    return final,result
