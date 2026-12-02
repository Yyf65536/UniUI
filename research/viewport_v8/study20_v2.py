"""Fixed20 within-model generation and offline arms. Direct code execution deferred.

No automatic resume, score reroll, result replacement, or provider-stop bypass.
"""
import fcntl
import math
import os
import random
import traceback
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v3.errors import parse_json
from viewport_v3_live.client import TerminalBatch,StopRun
from .replay import OUT
from . import probe as engine
from . import probe_v3 as isolated
from .producer_v9 import request as dsl_request
from .owned_root_diagnostics_v2 import validate
from .direct_rn_v2 import request as direct_request
from .transport_v2 import Client
from .ablation_pipeline_v2 import run as offline

N=OUT/'fixed20-within-model-study-18-inputbinding1'
MODELS=('glm-5.3-flash','deepseek-v4.1-flash')
ARMS=('full','direct_rn','minus_orientation','minus_feedback','raw')
CAPS={'full':110,'direct_rn':25}


def postprocess(folder,shallow,local,entry,initial,result):
    rows=offline(initial,folder/'offline-arms',entry)
    full=next(r for r in rows if r['arm']=='full');final=Path(full['final_folder'])
    return final,read(final/'STRONG_GATE.json'),rows


def configure(model):
    isolated.configure(model)
    engine.N=N/model/'full';engine.MODEL=model
    isolated.request=dsl_request;isolated.validate=validate
    engine.orientation=lambda s,l,e:(s,l,{'changes':[],'deferred_to':'ablation_pipeline_v2'})
    engine.feedback.postprocess=postprocess


def prepare():
    assert not N.exists(),'new frozen output directory required'
    draft=read(OUT/'STUDY_DRAFT.v8.json');sources=read(OUT/'SOURCES.revision3.json');pages=draft['pages']
    assert len(pages)==20 and len(set(pages))==20 and set(sources)==set(pages)
    assert sum(math.ceil(len(sources[p]['preflight']['groups'])/12)+math.ceil(len(sources[p]['preflight']['groups'])/3) for p in pages)==89
    history=read(OUT/'HISTORY_RECHECK.v6.json');assert history['all_equal']
    N.mkdir();save(N/'SOURCES.json',sources);save(N/'SOURCE_GOLD.json',read(OUT/'SOURCE_GOLD.v2.json'))
    rng=random.Random(20261105);schedule=[]
    for model in MODELS:
        order=['full']*10+['direct_rn']*10;rng.shuffle(order)
        for page,first in zip(pages,order):
            for arm in (first,'direct_rn' if first=='full' else 'full'):
                schedule.append({'model':model,'page':page,'arm':arm})
        for arm in ('full','direct_rn'):
            target=N/model/arm;target.mkdir(parents=True);save(target/'SOURCES.json',sources)
    save(N/'SCHEDULE.json',schedule)
    matrix=[dict(model=m,page=p,arm=a,availability='not_run',metrics=None,strict_pass=None,
                 first_generation_evaluable=None,generation_status='not_run') for m in MODELS for p in pages for a in ARMS]
    save(N/'INITIAL_MATRIX.json',matrix);save(N/'MATRIX.json',matrix)
    files=list((ROOT/'research').glob('viewport_v*/*.py'))+list((ROOT/'research/viewport_v8').glob('*.cjs'))
    files+=list((ROOT/'renderers').glob('*diagnostics*.js'))
    files += [ROOT/'src/uniui/llm.py',ROOT/'scripts/local_pilot.py',ROOT/'src/uniui/fullpage_metrics.py',
        ROOT/'src/uniui/element_metrics.py',ROOT/'research/run_blind_eval_twenty.py',ROOT/'.local/evaluation-vision-ocr-v1',
        ROOT/'outputs/expanded178-crossmodel-20261028/FINAL_METRIC_PROTOCOL.json',
        ROOT/'outputs/uniform-viewport20-3model-20261103/PROTOCOL.json']
    files += [N/name for name in ('SOURCES.json','SOURCE_GOLD.json','SCHEDULE.json','INITIAL_MATRIX.json')]
    files += list(N.glob('*/*/SOURCES.json'))
    upstream_path=ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json'
    upstream=read(upstream_path)['bindings']
    assert len(upstream)==267 and all(sha(p)==h for p,h in upstream.items())
    files += [upstream_path]+[Path(p) for p in upstream]
    ocr_bindings=[]
    for entry in sources.values():
        for key in ('source','native_content','reference'):
            p=Path(entry['receipt'][key]);assert sha(p)==entry['receipt'][key+'_sha256'];files.append(p)
        p=Path(entry['review']['ocr_path'])
        origin=str(p).replace('/length-continuation-4/guigroup/','/input-range-recovery-3/guigroup/')
        expected=upstream[origin]
        assert sha(p)==expected
        if 'ocr_sha256' in entry['review']:assert entry['review']['ocr_sha256']==expected
        files.append(p);ocr_bindings.append({'path':str(p),'sha256':expected,'frozen_upstream_origin':origin})
    save(N/'OCR_BINDINGS.json',ocr_bindings);files.append(N/'OCR_BINDINGS.json')
    weights=read(ROOT/'outputs/uniform-viewport20-3model-20261103/PROTOCOL.json')['metric_weight_bindings']
    assert all(sha(p)==h for p,h in weights.items())
    save(N/'FREEZE.json',{str(p):sha(p) for p in files})
    protocol={'created':now(),'status':'frozen_before_requests','models':list(MODELS),'pages':pages,'arms':list(ARMS),
        'comparison':'paired same page within each model, not model ranking or isolated causal DSL effect',
        'initial_full_stages_per_model':89,'initial_direct_requests_per_model':20,'initial_total':218,
        'physical_caps_per_model':CAPS,'combined_physical_cap':270,'development_calls_excluded_but_reported':84,
        'source':'same source3 canonical screenshot/OCR/group evidence/palette/raster ink/color for full and direct',
        'grouping':'borrowed upstream GUIGroup, not a paper contribution; no new grouping calls',
        'initial_matrix_cells':200,'repetitions':1,'counterbalance_seed':20261105,
        'sdk_retries':0,'max_output_tokens':16384,'structural_corrections_per_generation_stage':1,
        'direct_correction':'one JSON transport-wrapper correction only; no post-generation TSX or visual repair; compile errors retained',
        'full_correction':'one structural DSL/schema/source-contract correction per stage; no post-render paid repair',
        'connection_attempts_max_including_history':3,'backoff_seconds':[5,15],
        'length_retry':False,'score_reroll':False,'candidate_selection':'fixed sequence, no quality scores used',
        'budget_exhaustion':'partial attempted page unavailable; subsequent tasks in capped model/arm remain explicit not_run',
        'provider_errors':'all other provider errors stop entire run; permission/balance/policy denial never bypassed',
        'local_errors':'stop and preserve artifacts; versioned local-only recovery requires inspection, no generation replay',
        'generated_code_execution':'full uses strict reviewed DSL compiler; direct TSX saved for separate code review before shared measurement',
        'full_producer':'producer_v9','full_validator':'owned_root_diagnostics_v2; exact acceptance unchanged',
        'transport':'transport_v2 independent legacy credentials only; gateway.example.invalid/v1; no official requests in this study',
        'reported_model_aliases':{'glm-5.3-flash':['glm-5.3-flash'],'deepseek-v4.1-flash':['deepseek-v4.1-flash','deepseek/deepseek-flash','deepseek-flash']},
        'offline_arms':'ablation_pipeline_v2; orientation includes source OCR direction, divider axis and trailing divider partition; feedback includes wrapping/minimum tracks/spacing/gutters/blank tracks',
        'ablation_limit':'same generated DSL held fixed; no claims about removing modules during model generation',
        'measurement':'evaluate_artifact_v2 and measure_available_v3, unchanged strict geometry1px and source anchors8/12px',
        'quality':'every available render measured irrespective of method conformance; per-metric null/n when original OCR rejects an annotation',
        'aggregation':'outcome_axes_v2: available and strict sets separately; paired per-metric means/n within model; no composite',
        'first_definition':'all initial logical model responses accepted and code renderable; physical first attempt and connection failures separate; ablations not new generations',
        'known_limits':['historical development20, not held-out','GLM source typography may not fit','spot control checks are not exhaustive functionality','direct/full decomposition and call budgets differ; report actual usage','direct instrumentation can be incomplete; no inference of layout correctness from unknown checks'],
        'historical_results_unchanged':True,'no_content_removal_font_shrink_constraint_relaxation':True,
        'weight_bindings':weights,'freeze_sha256':sha(N/'FREEZE.json')}
    save(N/'PROTOCOL.json',protocol)
    save(N/'PROGRESS.json',{'status':'prepared','pid':None,'completed_tasks':0,'total_tasks':len(schedule),
         'protocol_sha256':sha(N/'PROTOCOL.json'),'capped':[]})
    print('frozen',len(matrix),'cells,270physical cap,80 generation tasks',flush=True)


def direct(client,model,page,entry):
    folder=N/model/'direct_rn'/('page-'+page);folder.mkdir(exist_ok=False)
    body,bindings=direct_request(model,entry,folder/'crops');repair=None
    for attempt in (1,2):
        if repair:
            body['input'][0]['content'].append({'type':'input_text','text':'Correct the JSON transport only. Return one nonempty tsx string field. Previous response: '+repair})
        text,_=client.call(f'p{page}-direct-v{attempt}',body,bindings)
        (folder/f'v{attempt}.txt').write_text(text)
        value,errors=parse_json(text,'direct_rn')
        valid=not errors and isinstance(value,dict) and set(value)=={'tsx'} and isinstance(value['tsx'],str) and bool(value['tsx'].strip())
        save(folder/f'v{attempt}.VALIDATION.json',{'valid':valid,'parse_errors':errors})
        if valid:
            (folder/'GeneratedScreen.tsx').write_text(value['tsx'])
            return {'generation_status':'code_saved_pending_review','availability':'pending_render',
                'code_path':str(folder/'GeneratedScreen.tsx'),'first_response_wrapper_valid':attempt==1,
                'schema_corrections':attempt-1,'metrics':None,'strict_pass':None,'first_generation_evaluable':None}
        repair=text
    raise TerminalBatch('DIRECT_JSON_CORRECTION_EXHAUSTED')


def verify():
    state=read(N/'PROGRESS.json')
    assert sha(N/'PROTOCOL.json')==state['protocol_sha256']
    assert sha(N/'FREEZE.json')==read(N/'PROTOCOL.json')['freeze_sha256']
    assert all(sha(p)==h for p,h in read(N/'FREEZE.json').items())


def run():
    with (N/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);verify()
        state=read(N/'PROGRESS.json');assert state['status']=='prepared','never replay an active/finished/stopped run'
        state.update(status='running',pid=os.getpid());save(N/'PROGRESS.json',state)
        cells=read(N/'MATRIX.json');index={(r['model'],r['page'],r['arm']):r for r in cells}
        sources=read(N/'SOURCES.json');clients={};capped=set()
        try:
            for task in read(N/'SCHEDULE.json'):
                model,page,arm=(task[k] for k in ('model','page','arm'));key=(model,arm)
                state['current_task']=task;save(N/'PROGRESS.json',state)
                if key in capped:
                    index[model,page,arm]['not_run_reason']='physical_cap_reached'
                    if arm=='full':
                        for a in ARMS:
                            if a!='direct_rn':index[model,page,a]['not_run_reason']='full_arm_physical_cap_reached'
                    save(N/'MATRIX.json',cells);continue
                if key not in clients:clients[key]=Client(N/model/arm,model,cap=CAPS[arm])
                client=clients[key]
                try:
                    if arm=='full':
                        configure(model);result=engine.page(client,page,sources[page]);save(N/model/arm/('page-'+page)/'RESULT.json',result)
                        for item in result['postprocess']:
                            target=index[model,page,item['arm']]
                            target.update(availability='evaluable_pending_metrics',generation_status='compiled_and_rendered',
                                render_folder=item['final_folder'],geometry_pass=item['geometry_pass'],metrics=None,strict_pass=None,
                                first_generation_evaluable=result['first_pipeline_contract'] if item['arm']=='full' else None,
                                initial_full_generation_first=result['first_pipeline_contract'],
                                schema_corrections=result['schema_corrections'])
                    else:
                        result=direct(client,model,page,sources[page]);save(N/model/arm/('page-'+page)/'RESULT.json',result)
                        index[model,page,arm].update(result)
                except (TerminalBatch,StopRun) as exc:
                    if isinstance(exc,StopRun) and str(exc)!='PHYSICAL_CAP':raise
                    if str(exc)=='PHYSICAL_CAP':capped.add(key);state['capped']=[list(k) for k in sorted(capped)]
                    affected=[a for a in ARMS if a!='direct_rn'] if arm=='full' else [arm]
                    for a in affected:index[model,page,a].update(availability='unavailable',generation_status='terminal_generation_failure',
                        error=str(exc),metrics=None,strict_pass=None,first_generation_evaluable=False if a in ('full','direct_rn') else None)
                    folder=N/model/arm/('page-'+page);folder.mkdir(exist_ok=True)
                    save(folder/'RESULT.json',{'status':'terminal_generation_failure','error':str(exc),'metrics':None})
                state['completed_tasks']+=1;save(N/'MATRIX.json',cells);save(N/'PROGRESS.json',state)
                print(model,page,arm,index[model,page,arm]['generation_status'],flush=True)
            verify();state['status']='generation_complete_pending_direct_review_and_all_metrics'
        except Exception as exc:
            state.update(status='stopped',error=type(exc).__name__+':'+str(exc))
            save(N/'STOP.json',{'created':now(),'error':state['error'],'traceback':traceback.format_exc(),'current_task':state.get('current_task')})
            raise
        finally:
            for client in clients.values():client.close()
            state['pid']=None;save(N/'PROGRESS.json',state)


if __name__=='__main__':
    import sys
    {'prepare':prepare,'run':run}[sys.argv[1]]()
