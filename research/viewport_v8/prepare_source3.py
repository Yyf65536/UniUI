"""Clarify stale prose against already-reviewed source2 editor/notice layers.

No images, OCR, boxes, ownership, topology, metrics or old source files change.
"""
from copy import deepcopy
from viewport_v4.common import read,save,sha,now
from .replay import OUT


def run():
    original=read(OUT/'SOURCES.revision2.json');sources=deepcopy(original);changes=[]
    replacements={
        'g06':'Underlying white note-composition editing surface extends from the header divider down to the editing toolbar, including the area behind the foreground creation-mode notice. The notice overlays this editor; it does not shorten the editor. No body text, embedded image or placeholder is visible.',
        'g07':'Foreground creation-mode notice overlays the lower portion of the white note editor. It contains the announcement about three note-creation methods and the “去切换” action with a chevron. The editor continues beneath it to the editing toolbar.'}
    for group in sources['177']['preflight']['groups']:
        if group['id'] in replacements:
            changes.append({'page':'177','group':group['id'],'field':'description','before':group['description'],'after':replacements[group['id']]})
            group['description']=replacements[group['id']]
    restored=deepcopy(sources)
    for change in changes:
        next(g for g in restored['177']['preflight']['groups'] if g['id']==change['group'])['description']=change['before']
    assert restored==original
    dest=OUT/'SOURCES.revision3.json';assert not dest.exists();save(dest,sources)
    save(OUT/'SOURCE_DESCRIPTION_REVISION3.json',{'created':now(),'prior_source':str(OUT/'SOURCES.revision2.json'),
        'prior_sha256':sha(OUT/'SOURCES.revision2.json'),'new_source':str(dest),'new_sha256':sha(dest),'changes':changes,
        'reason':'source2 expanded editable surface under a reviewed foreground layer but kept an older above-notice description; remove that contradiction',
        'all_other_source_values_unchanged':True,'gold_labels_boxes_controls_unchanged':True,
        'geometry_tolerance_unchanged':True,'new_API_calls':0,'source_GUIGroup_is_borrowed':True,
        'prospective_only':'development8 remains bound to source2; no rescoring or rewriting that run'})
    save(OUT/'GOLD_COMPATIBILITY.revision3.json',{'source3_sha256':sha(dest),'source_gold_v2_sha256':sha(OUT/'SOURCE_GOLD.v2.json'),
        'all20_images_OCR_source_geometry_topology_unchanged':True,'changes_only_two177_descriptions':True,
        'existing_gold_v2_labels_controls_and_thresholds_compatible':True,'gold_file_unchanged':True})
    print('source3 created; only two stale descriptions changed',flush=True)


if __name__=='__main__':run()
