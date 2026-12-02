"""Versioned source editor/notice interpretation and source color evidence."""
from copy import deepcopy
from viewport_v4.common import ROOT,read,save,sha,now
from .layer_context import adapt
from .source_palette import observe
from .replay import OUT

def main():
    sources=read(OUT/'SOURCES.draft.json');entry=sources['177']
    pre=next(x for x in read(ROOT/'outputs/viewport-v3-p0-offline-20261104/run-3/PREFLIGHT.json') if x['page']=='177')
    review=deepcopy(entry['review'])
    review.update(revision='v8-source-editor-overlay-2',created=now(),annotation_context='Known development page, source-reviewed after error diagnosis; not an unseen annotation.')
    review['core_corrections']=[
        {'id':'g06','old_native_core':[0,448,1080,1682],'new_native_core':[0,448,1080,1760],
         'evidence':'Blank editable panel continues behind notice to gray toolbar surface at native y1760, canonical611.11.'},
        {'id':'g08','old_native_core':[23,1783,1045,1848],'new_native_core':[0,1760,1080,1872],
         'evidence':'Toolbar logical surface includes its background and padding rather than only the icon/text ink.'}]
    review['layers'].append({'id':'g07','targets':['g06'],'relation':'occluding',
        'evidence':'Notice is foreground over the blank editing panel and does not terminate the input region.'})
    review['layer_context']=[{'id':'g07','native_box':[0,1682,1080,1760],
        'evidence':'Foreground notice row context above toolbar; only overlap with editor g06 declared. Banner core unchanged.'}]
    entry['preflight']=adapt(pre,review);entry['review']=review
    save(OUT/'SOURCE177_EDITOR_LAYER_REVIEW.v2.json',review);save(OUT/'SOURCES.revision2.json',sources)
    palettes={page:observe(e) for page,e in sources.items()}
    save(OUT/'SOURCE_PALETTE.json',{'source_sha256':sha(OUT/'SOURCES.revision2.json'),'pages':palettes,'generated_outputs_used_for_colors':False})
    print('source177',[(g['id'],g['box']) for g in entry['preflight']['groups'] if g['id'] in ['g06','g07','g08']])
    print('palette177g02',palettes['177']['g02']['dominant_colors'])

if __name__=='__main__':main()
