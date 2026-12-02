"""Offline, versioned replay of preserved V7 outputs. No provider client."""
import fcntl
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v4.contracts import check_local
from viewport_v4.live import base
from viewport_v6.pipeline import emit_checked
from viewport_v7 import run as old_run
from .source_layout import repair

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
SOURCES=ROOT/'outputs/viewport-v5-layout-crossmodel-20261105/SOURCES.json'
INPUTS={
    'glm-5.3-flash':ROOT/'outputs/viewport-v7-glm-continuation-1-20261105',
    'deepseek-v4.1-flash':ROOT/'outputs/viewport-v7-deepseek-continuation-1-20261105',
}

def run():
    OUT.mkdir(exist_ok=True)
    with (OUT/'offline.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        # Rebind only the imported renderer's output lock, never its files.
        old_run.N=OUT
        for model,origin in INPUTS.items():
            dest=OUT/'orientation-replay'/model
            if (dest/'RESULT.json').exists():continue
            dest.mkdir(parents=True,exist_ok=False)
            source=origin/model/'page-2/first-renderable';entry=read(SOURCES)['2']
            paths=[source/'shallow.json',source/'local.json',source/'STRONG_GATE.json',SOURCES]
            before={str(p):sha(p) for p in paths}
            sh,local,proof=repair(read(paths[0]),read(paths[1]),entry)
            base.check(check_local(local,sh,entry['preflight']['groups']))
            save(dest/'REPAIR.json',proof);save(dest/'INPUT_BINDING.json',before)
            first=dest/'orientation-only';result=emit_checked(first,sh,local,entry['preflight'])
            initial=result
            final,result,steps=old_run.postprocess(dest,sh,local,entry,first,result)
            assert all(sha(p)==d for p,d in before.items())
            save(dest/'RESULT.json',{'created':now(),'page':'2','model':model,'api_requests':0,
                'original_geometry':read(paths[2]),'orientation_only_geometry':initial,
                'final_geometry':result,'final_folder':str(final),'steps':steps,
                'historical_inputs_unchanged':True,'visual_review':'pending'})
            print(model,'orientation',initial['geometry_check_passed'],'final',result['geometry_check_passed'],flush=True)

if __name__=='__main__':run()
