import os, subprocess
from pathlib import Path
from viewport_v3_live.run import ROOT, OLD, P0, NODE, read, now, snapshot
from viewport_v3_live.client import save,sha
from viewport_v3_live.geometry_gate_v2 import gate
B=ROOT/'outputs/viewport-v3-openai-stability-20261104'
OUT=ROOT/'outputs/viewport-v4-stability-20261104'
def render(folder,unified):
    folder=Path(folder);env=dict(os.environ)
    env['PATH']=str(Path(NODE).parent)+os.pathsep+env.get('PATH','')
    w,h=unified['canvas']
    cmd=[NODE,str(ROOT/'renderers/expo-render-v4-diagnostics.js'),str(folder/'GeneratedScreen.tsx'),
         '--expo-dir',str(ROOT/'renderers/expo-runner'),'--output-dir',str(folder/'render'),
         '--width',str(w),'--height',str(h),'--port','8093','--timeout','120000']
    with (folder/'render.log').open('x') as log:
        r=subprocess.run(cmd,cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=210)
    save(folder/'RENDER.json',{'exit_code':r.returncode,'command':cmd,'typecheck_required':True})
    if r.returncode:raise RuntimeError('RENDER_FAILED:'+str(folder))
    report=gate(unified,read(folder/'render/GeneratedScreen.json'))
    save(folder/'GEOMETRY.json',report)
    return report

def init():
    OUT.mkdir(exist_ok=False)
    preserved=snapshot()
    for p in B.rglob('*'):
        if p.is_file():preserved[str(p)]=sha(p)
    save(OUT/'PRESERVED_BEFORE.json',preserved)
    save(OUT/'PROTOCOL.json',{'created_utc':now(),'fixed_pages':['373','21','159','129','2','177'],
         'purpose':'development stability repair; original protocols and scores unchanged',
         'openai_max_new_physical_requests':48,'legacy_gate':'all six OpenAI/saved-OpenAI pages pass strict node/glyph and content-preserving gates first',
         'glm_max_new_physical_requests':40,'deepseek_max_new_physical_requests':40,
         'sdk_retries':0,'max_output_tokens':16384,'connection_attempts_per_exact_request':3,
         'connection_backoff_seconds':[5,15],'corrections_per_batch':1,'length_retry':False,
         'provider_refusal_permission_balance_policy':'stop; preserve original response',
         'geometry_tolerance_px':1,'spacing_repair':'finite deterministic candidates; content, hierarchy, typography, actions immutable; no clipping or per-leaf positions',
         'source_topology':'explicit versioned source-only corrections and typed relations; unknown overlap remains error',
         'previous_openai_physical_requests':29,'previous_original_benchmark_physical_requests':157,
         'preserved_manifest_sha256':sha(OUT/'PRESERVED_BEFORE.json')})
    save(OUT/'ACTIVE_HANDOFF.json',{'status':'offline_repair','pid':None,'original_results_readonly':True})

def verify():
    failures=[p for p,d in read(OUT/'PRESERVED_BEFORE.json').items() if sha(p)!=d]
    if failures:raise RuntimeError('PRESERVATION_FAILED:'+str(failures))
    return {'files':len(read(OUT/'PRESERVED_BEFORE.json')),'unchanged':True}
