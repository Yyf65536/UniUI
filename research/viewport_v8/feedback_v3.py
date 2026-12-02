"""Finite, evidence-driven layout feedback with unchanged rendering gates."""
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import read,save,sha
from viewport_v6.pipeline import emit_checked
from viewport_v6.offline import invariant,FACTORS
from .minimum_tracks import allocate
from .axis_spacing import axes,adjust

def replay(source,dest,entry):
    source=Path(source);dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    sh=read(source/'shallow.json');original=read(source/'local.json');local=deepcopy(original)
    result=read(source/'STRONG_GATE.json');diagnostics=read(source/'render/GeneratedScreen.json')['diagnostics']
    bad={e.get('group') for e in result['issues']};changes=[];steps=[];final=source
    for item in local['locals']:
        if item['group_id'] in bad:
            item['root'],delta=allocate(item['root'],diagnostics)
            changes.extend(dict(x,group=item['group_id']) for x in delta)
    if changes:
        final=dest/'minimum-tracks';result=emit_checked(final,sh,local,entry['preflight'])
        steps.append({'kind':'minimum_tracks','changes':changes,'issues_after':len(result['issues'])})
    baseline=deepcopy(local);seen_axes={}
    for factor in FACTORS:
        observed=axes(result['issues'])
        if not observed:break
        for gid,directions in observed.items():seen_axes.setdefault(gid,set()).update(directions)
        trial=deepcopy(local);deltas=[]
        for before,after in zip(baseline['locals'],trial['locals']):
            gid=before['group_id']
            if gid in observed:
                after['root'],delta=adjust(before['root'],factor,seen_axes[gid]);deltas.extend(dict(x,group=gid) for x in delta)
            invariant(before['root'],after['root'])
        final=dest/('axis-spacing-'+str(factor));result=emit_checked(final,sh,trial,entry['preflight']);local=trial
        steps.append({'kind':'axis_spacing','factor':factor,'axes':{k:sorted(v) for k,v in seen_axes.items()},'changes':deltas,'issues_after':len(result['issues'])})
    save(dest/'RESULT.json',{'source':str(source),'source_local_sha256':sha(source/'local.json'),'final_folder':str(final),
        'geometry':result,'steps':steps,'new_api_calls':0,'selection':'fixed first strict geometry pass; no source alignment or image-score selection',
        'fonts_text_actions_assets_hierarchy_preserved':True,'visual_review':'pending'})
    return final,result

if __name__=='__main__':
    from .replay import OUT
    n=OUT/'legacy-development-2-glm-5.3-flash'
    final,result=replay(n/'page-2/first-renderable',OUT/'minimum-track-axis-replay-1',read(n/'SOURCES.json')['2'])
    print('strict geometry',result['geometry_check_passed'],'issues',len(result['issues']),'final',final,flush=True)
