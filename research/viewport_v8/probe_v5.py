"""One fixed complete-page readiness probe/model, separate from formal20."""
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
from . import probe as engine
from . import probe_v3 as isolated
from .producer_v5 import request
from .diagnostics_v3 import validate
from .feedback_v4 import replay
from .replay import OUT

PAGES=['177']
CAP=8


def postprocess(folder,shallow,local,entry,initial,result):
    final,result=replay(initial,folder/'feedback-v4',entry)
    return final,result,read(folder/'feedback-v4/RESULT.json')['steps']


def configure(model):
    assert model in ('glm-5.3-flash','deepseek-v4.1-flash')
    isolated.configure(model)
    engine.N=OUT/('full-page-development-8-'+model);engine.PAGES=PAGES;engine.CAP=CAP
    isolated.request=request;isolated.validate=validate
    engine.feedback.postprocess=postprocess
    return engine.N


def prepare(model):
    n=configure(model);n.mkdir(exist_ok=False)
    sources=read(OUT/'SOURCES.revision2.json');save(n/'SOURCES.json',{p:sources[p] for p in PAGES})
    files=list((ROOT/'research').glob('viewport_v*/*.py'))+list((ROOT/'research/viewport_v8').glob('*.cjs'))
    files += [n/'SOURCES.json',OUT/'SOURCE_GOLD.v2.json',ROOT/'src/uniui/llm.py',ROOT/'scripts/local_pilot.py']
    files += list((ROOT/'renderers').glob('*diagnostics*.js'))
    for p in PAGES:
        e=sources[p]
        for key in ['source','native_content','reference']:
            path=Path(e['receipt'][key]);assert sha(path)==e['receipt'][key+'_sha256'];files.append(path)
        path=Path(e['review']['ocr_path']);assert sha(path)==e['review']['ocr_sha256'];files.append(path)
    save(n/'FREEZE.json',{str(p):sha(p) for p in files})
    save(n/'PROTOCOL.json',{'created':now(),'model':model,'pages':PAGES,'purpose':'one complete development page readiness, not formal20',
        'planned_initial_stages':4,'physical_cap':CAP,'combined_two_model_cap':16,'max_output_tokens':16384,
        'structural_corrections_per_stage':1,'sdk_retries':0,'length_retry':False,'connection_attempts_max_including_history':3,
        'backoff_seconds':[5,15],'other_provider_errors':'stop and preserve; no refusal or permission bypass',
        'producer':'producer_v5','validator':'diagnostics_v3','feedback':'feedback_v4',
        'same_methods_across_models':True,'canonical_constraints_unchanged':True,'old_results_unchanged':True,
        'first_raw_first_pipeline_initial_geometry_final_geometry_separate':True,
        'no_geometry_paid_retry':True,'no_score_reroll':True,'stop_after_this_one_page':True,
        'source_gold_sha256':sha(OUT/'SOURCE_GOLD.v2.json'),'frozen':sha(n/'FREEZE.json'),
        'credits':'GUIGroup borrowed upstream; historical development page, not independent evaluation',
        'success_requires':'source geometry, component/label positions, real control checks, visual review; not just bounding-box fit'})
    save(n/'PROGRESS.json',{'status':'prepared','pid':None,'pages':{}})


if __name__=='__main__':
    import sys
    action,model=sys.argv[1:]
    if action=='prepare':prepare(model)
    elif action=='run':configure(model);engine.run()
    else:raise ValueError(action)
