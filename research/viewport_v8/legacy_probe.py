"""Fixed two-page cross-model repair probe, separate from formal20 arms."""
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v7.deepseek_client_confirmed import Client as LegacyClient
from . import probe as engine
from .producer_v2 import request
from .replay import OUT

PAGES=['2','177'];CAP=24

def configure(model):
    assert model in ('glm-5.3-flash','deepseek-v4.1-flash')
    engine.N=OUT/('legacy-development-2-'+model)
    engine.MODEL=model;engine.PAGES=PAGES;engine.CAP=CAP;engine.request=request
    engine.Client=lambda root,cap:LegacyClient(root,model,cap)
    return engine.N

def prepare(model):
    dest=configure(model);dest.mkdir(exist_ok=False)
    source=read(OUT/'SOURCES.revision2.json');save(dest/'SOURCES.json',{p:source[p] for p in PAGES})
    paths=list((ROOT/'research').glob('viewport_v*/*.py'))+[dest/'SOURCES.json',ROOT/'src/uniui/llm.py',ROOT/'scripts/local_pilot.py']
    save(dest/'FREEZE.json',{str(p):sha(p) for p in paths})
    save(dest/'PROTOCOL.json',{'created':now(),'scope':'bounded first-generation/layout repair probe; not formal20 control results',
        'model':model,'pages':PAGES,'physical_cap':CAP,'planned_initial_stages':12,'max_output_tokens':16384,'sdk_retries':0,
        'structural_corrections_per_batch':1,'transport_attempts_per_exact_request_including_history':3,'backoff_seconds':[5,15],
        'length_retry':False,'paid_geometry_retry':False,'other_provider_errors':'stop, preserve; never bypass denial/permission/balance',
        'request_builder':'viewport_v8.producer_v2.request; uniform flat-parent schema, source palette evidence',
        'source_version':sha(dest/'SOURCES.json'),'implementation_freeze':sha(dest/'FREEZE.json'),
        'source_revision':'page177 note input continues under declared foreground notice; exact native coordinate transform; strict overlap validation',
        'controls':'same bounded transport/layout process for GLM and DeepSeek; model rankings not the objective',
        'legacy_credentials_only':True,'old_results_preserved':True,'model_aliases':read(ROOT/'research/viewport_v7/DEEPSEEK_MODEL_PREFERENCE.json') if model.startswith('deepseek') else [model],
        'first_success_definition':'first pipeline contract, render/geometry and source layout reported separately; never count a corrected stage as first-pass'})
    save(dest/'PROGRESS.json',{'status':'prepared','pid':None,'pages':{}})

if __name__=='__main__':
    import sys
    action,model=sys.argv[1:]
    if action=='prepare':prepare(model)
    elif action=='run':configure(model);engine.run()
    else:raise ValueError(action)
