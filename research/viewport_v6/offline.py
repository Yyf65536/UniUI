import os,fcntl
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v4.live import emit_render
from viewport_v5.alignment import compare

OLD=ROOT/'outputs/viewport-v5-layout-crossmodel-20261105'
OUT=ROOT/'outputs/viewport-v6-glm-stability-20261105'
FACTORS=(.75,.5,.25,0)
SPACING={'gap','padding','paddingTop','paddingBottom','paddingLeft','paddingRight','marginTop','marginBottom','marginLeft','marginRight'}

def adjust(root,factor):
    n=deepcopy(root)
    def walk(x):
        for k,v in x.get('style',{}).items():
            if k in SPACING and isinstance(v,(int,float)) and v>0:x['style'][k]=round(v*factor,6)
        for c in x.get('children',[]):walk(c)
    walk(n)
    return n

def invariant(before,after):
    assert before.keys()==after.keys()
    assert before.get('style',{}).keys()==after.get('style',{}).keys()
    for k,v in before.items():
        if k=='children':
            assert len(v)==len(after[k])
            for a,b in zip(v,after[k]):invariant(a,b)
        elif k=='style':
            for name,value in v.items():
                if name in SPACING and isinstance(value,(int,float)) and value>0:assert 0<=after[k][name]<=value
                else:assert after[k][name]==value
        else:assert after[k]==v

def repair(page,src,dest,entry):
    local=read(src/'local.json');original=deepcopy(local);sh=read(src/'shallow.json')
    result=read(src/'STRONG_GATE.json');final=src;chosen={}
    attempts=[]
    for factor in FACTORS:
        bad={e.get('group') for e in result['issues']}
        if not bad:break
        trial=deepcopy(local)
        for a,b in zip(original['locals'],trial['locals']):
            if a['group_id'] in bad:b['root']=adjust(a['root'],factor)
            invariant(a['root'],b['root'])
        folder=dest/('spacing-'+str(factor));folder.mkdir(parents=True,exist_ok=False)
        result=emit_render(folder,sh,trial,entry['preflight'])
        remaining={e.get('group') for e in result['issues']}
        for gid in bad-remaining:chosen[gid]=factor
        local=trial;final=folder
        attempts.append({'factor':factor,'groups_adjusted':sorted(bad),'issue_count':len(result['issues']),'remaining_groups':sorted(remaining)})
        save(dest/'PROGRESS.json',{'page':page,'attempts':attempts,'pid':os.getpid()})
        print(page,factor,len(result['issues']),sorted(remaining),flush=True)
    for a,b in zip(original['locals'],local['locals']):invariant(a['root'],b['root'])
    row={'page':page,'status':'geometry_passed' if result['geometry_check_passed'] else 'geometry_failed','final_folder':str(final),
         'attempts':attempts,'group_spacing_factors':chosen,'content_tree_typography_asset_dimensions_preserved':True,
         'issues':result['issues'],'alignment':compare(entry,read(final/'render/GeneratedScreen.json'))}
    save(dest/'RESULT.json',row)
    return row

def run():
    OUT.mkdir(exist_ok=False)
    preserved={str(p):sha(p) for base in [OLD,ROOT/'research/viewport_v4',ROOT/'research/viewport_v5'] for p in base.rglob('*') if p.is_file()}
    save(OUT/'PRESERVED_BEFORE.json',preserved)
    save(OUT/'PROTOCOL.json',{'created_utc':now(),'offline_pages':['373','21'],'spacing_factors':FACTORS,
        'selection':'first strict geometry pass per group, never image scores; failed groups only',
        'immutable':'all content, tree, typography, actions, dimensions, nonspacing styles, ownership, compiler, gate tolerance',
        'new_physical_requests':0,'original_scores_unchanged':True})
    with (OUT/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        save(OUT/'ACTIVE_HANDOFF.json',{'status':'offline_running','pid':os.getpid()})
        rows=[];sources=read(OLD/'SOURCES.json')
        try:
            for page in ['373','21']:
                src=OLD/'map-json-repair-2/glm-5.3-flash'/f'page-{page}/initial'
                rows.append(repair(page,src,OUT/f'offline-page-{page}',sources[page]))
            for p,d in preserved.items():assert sha(p)==d,p
            save(OUT/'OFFLINE_SUMMARY.json',{'rows':rows,'history_files_unchanged':len(preserved),'physical_requests':0})
            save(OUT/'ACTIVE_HANDOFF.json',{'status':'offline_completed','pid':None})
        except Exception as e:
            save(OUT/'ACTIVE_HANDOFF.json',{'status':'stopped','pid':None,'error':str(e)});raise
if __name__=='__main__':run()
