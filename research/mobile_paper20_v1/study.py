"""Fixed20 within-model RN experiment runner. No HTML experiment is launched."""
import fcntl,json,math,os,subprocess,traceback
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
from viewport_v3_live.client import StopRun,TerminalBatch
from viewport_v3.errors import ContractError
from paper_pipeline_v1_1.render import Emitter
from .data import N,O,OLD
from .length_policy import LADDERS
from .length_client import Client
from .prompts import baseline,curated,feedback,code_body
from .engine import NamedClient,generate_dsl,generate_code,measure,available,visual_code,visual_dsl,offline_arms,code_attempt

MODELS=list(LADDERS)
GCS=['G1C1','G1C0','G0C1','G0C0']
ARMS=['B0','B1','B2','B3','B4','B5']+[gc+f'D{d}F{f}' for gc in GCS for d in (0,1) for f in (0,1)]+[gc+'FULL' for gc in GCS]+['NO_ADAPT','NO_LAYOUT_REPAIR','GENERATED','V','T']


def prepare():
    sources=read(N/'SOURCES.json');pages=read(OLD/'PROTOCOL.json')['pages'];bindings=read(N/'PREPARATION_BINDINGS.json')
    # Historical release and upstream files are verified, never edited.
    parent=ROOT/'outputs/deepseek-output-budget-v1_1-20261109/METHOD_FREEZE.json'
    release=read(parent); values=release.get('bindings',release)
    assert all(sha(f)==h for f,h in values.items()),'HISTORICAL_RELEASE_DRIFT'
    initial=sum(math.ceil(len(sources[p]['preflight']['groups'])/12)+math.ceil(len(sources[p]['preflight']['groups'])/3) for p in pages)
    assert initial==89
    templates=O/'offline-divider-axis-19/isolated-expo'
    for i,m in enumerate(MODELS):
        dest=N/m/'expo';dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists():subprocess.run(['cp','-cR',str(templates),str(dest)],check=True)
        # Renderers mutate only these independent CoW copies, never the frozen project.
        assert not dest.is_symlink()
    implementation={str(p):sha(p) for package in ['mobile_paper20_v1','paper_pipeline_v1','paper_pipeline_v1_1'] for p in (ROOT/'research'/package).glob('*') if p.is_file()}
    for p,h in values.items():
        if '/research/' in p or '/src/uniui/' in p or '/scripts/' in p or ('/renderers/' in p and '/node_modules/' not in p):implementation[p]=h
    # New mutable module is absent from parent; intentional extension only.
    protocol=dict(created_utc=now(),status='authorized_prepared',authorization_reference='User 2026-11-10: coordinate HTML, plan mobile experiments and run all specified pilot arms on existing20; auto increase output budget on observed length exhaustion.',
        models=MODELS,pages=pages,arms=ARMS,repeated_pages=pages[:3],repeat_count=3,
        parent_release=str(parent),parent_release_sha256=sha(parent),input_bindings=bindings,implementation_bindings=implementation,
        length_ladders=LADDERS,physical_caps={m:1800 for m in MODELS},logical_caps={m:1400 for m in MODELS},total_physical_cap=5400,
        sdk_retries=0,transport_attempts_per_tier=3,backoff_seconds=[5,15],official_proxy='http://127.0.0.1:7890',
        output_length_trigger='Explicit length terminal AND observed output usage >= requested cap. Ambiguous/unknown length-context stops; hard context/cap refusal/permissions/balance/policy stops. No content truncation.',
        baseline='B0 screenshot only; B2 screenshot + all original OCR/UIED, no curated evidence. B1/B3 one own-preview visual revision. B4/B5 fixed budget curve, latest structurally renderable output, no metric selection.',
        factors=dict(G='explicit grouped source vs full-page generic frame; task decomposition/call count changes; G0 retains all OCR and source content',C='only local source image crops; G0C1 anonymous details retain upstream crop computation',D='curated source → batched DSL vs whole-screen direct RN; same source types, different decomposition, not isolated DSL causal proof',F='one whole-page visual revision after structural generation, independent of whether one structural correction was used; unlike HTML shared second-slot schedule'),
        structural_corrections='At most one per DSL shallow/local stage; at most one JSON/TSX/typecheck correction for direct code. Visual feedback has no repair retry.',
        full='F1 DSL + unchanged source adaptation and deterministic layout replay. NO_ADAPT/NO_LAYOUT_REPAIR/GENERATED share accepted G1C1D1F1 output.',
        budget_curve='Per page per baseline: 2 × original grouped shallow/local initial stage count logical calls; structural/visual calls count; cap independent of G0 group count. Equal logical ceiling only, not equal actual tokens/cost or source preparation.',
        template='T nested at G1C1FULL: identical final executable DSL only, one model-to-RN mapping, no screenshot/OCR/model feedback; strict compiler comparator is same source DSL.',
        validation_ablation='V exact original first stage replay, no sampling; failure if any first stage invalid. Not an image-quality module.',
        reproducibility='First three predeclared cohort pages × three repeats of full and raw-perception baseline; original run is repeat0; repeat1/2 separately reported, never pooled into20 means.',
        primary_metric='ssim_rgb_fullframe_v1; all14 unchanged metrics retained. matched_center_distance_diagonal and text_box_iou_coverage are source-matched layout diagnostics independent of generated group IDs. Success, geometry and visibility separate; no composite.',
        comparisons='Within each model paired page contrasts with per-metric n, bootstrap95% CI seed20261110, sign-flip and Holm for predefined primary family; report all directions.',
        primary_contrasts=[['G1C1FULL','B0'],['G1C1FULL','B2'],['G1C1FULL','B1'],['G1C1FULL','B3'],['G1C1FULL','B4'],['G1C1FULL','B5'],['G1C1D1F0','G1C1D0F0'],['G1C1D1F1','G1C1D0F1'],['G1C1FULL','G0C1FULL'],['G1C1FULL','G1C0FULL'],['G1C1FULL','G0C0FULL'],['G1C1FULL','NO_ADAPT'],['G1C1FULL','NO_LAYOUT_REPAIR'],['G1C1FULL','T']],
        feedback_contrasts=[['G1C1D1F1','G1C1D1F0'],['G1C1D0F1','G1C1D0F0']],feedback_interaction='(D1F1-D1F0)-(D0F1-D0F0) on four-way common pages; include in primary Holm family',
        nonclaims=['GUIGroup borrowed upstream','development20 not heldout','RN-Web typecheck/capture not device native proof','no fabricated human study or independent semantic annotations','icons/artwork exact identity waived equally; their footprints retained'],historical_results_unchanged=True)
    save(N/'PROTOCOL.json',protocol);save(N/'PROTOCOL_BINDING.json',dict(sha256=sha(N/'PROTOCOL.json')))
    matrix=[dict(model=m,page=p,arm=a,status='not_run',metrics=None,render_folder=None) for m in MODELS for p in pages for a in ARMS]
    save(N/'INITIAL_MATRIX.json',matrix)
    for m in MODELS:save(N/m/'MATRIX.json',[r for r in matrix if r['model']==m])
    save(N/'PREPARED.json',dict(created=now(),original_initial_stages_per_model=initial,planned_main_rows=len(matrix),original_history_verified=len(values),new_api_calls=0))
    print('Frozen',len(matrix),'main rows; finite5400 physical cap including all failed/retried calls',flush=True)


def outcome(folder,result,**more):
    return dict(status='success' if available(result) else 'failed',render_folder=str(folder) if available(result) else None,metrics=None,
                geometry_pass=result.get('geometry_pass'),anchor_pass=result.get('anchor_gate_pass'),typechecked=result.get('typechecked'),error=None if available(result) else result.get('errors',result['status']),**more)


def run(model):
    assert model in MODELS
    protocol=read(N/'PROTOCOL.json');assert sha(N/'PROTOCOL.json')==read(N/'PROTOCOL_BINDING.json')['sha256']
    root=N/model;root.mkdir(exist_ok=True)
    with (root/'process.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if (root/'STOP.json').exists():raise StopRun('PRESERVED_STOP_REQUIRES_EXPLICIT_RECOVERY')
        sources=read(N/'SOURCES.json');variants=read(N/'SOURCE_VARIANTS.json');evidence=read(N/'SOURCE_ADVANCES.json');raw=read(N/'RAW_PERCEPTION.json');gold=read(N/'SOURCE_GOLD.json')['pages']
        rows=read(root/'MATRIX.json');index={(r['page'],r['arm']):r for r in rows}
        client=Client(root,model,N/'PROTOCOL.json',proxy=protocol['official_proxy'])
        state=dict(status='running',pid=os.getpid(),started=now(),current_task=None)
        def commit(page,arm,value):
            index[page,arm].update(value);save(root/'MATRIX.json',rows)
        def progress(page,task):
            state.update(current_task=dict(page=page,task=task),closed_rows=sum(r['status']!='not_run' for r in rows),updated=now());save(root/'PROGRESS.json',state)
            print(model,page,task,state['closed_rows'],flush=True)
        try:
            for page in protocol['pages']:
                original=sources[page];emitter=Emitter(gold[page],root/'expo',port=8291+MODELS.index(model))
                for gc in GCS:
                    if all(index[page,a]['status']!='not_run' for a in [gc+'FULL']+[gc+f'D{d}F{f}' for d in (0,1) for f in (0,1)]):continue
                    progress(page,gc);entry=variants[page][gc[:2]];ev=evidence[page][gc[:2]];crop=gc[-1]=='1'
                    for d in (1,0):
                        arm=gc+f'D{d}';cell=root/arm/('page-'+page);c=NamedClient(client,arm)
                        if index[page,arm+'F1']['status']!='not_run':continue
                        try:
                            if d:
                                gen=generate_dsl(c,model,page,entry,ev,original,cell/'initial',crop)
                                measured=measure(cell/'initial',entry,emitter,True)
                                commit(page,arm+'F0',outcome(cell/'initial',measured,**{k:v for k,v in gen.items() if k!='status'}))
                                if not available(measured):raise TerminalBatch('INITIAL_RENDER_FAILED')
                                visual=visual_dsl(c,model,page,entry,ev,original,cell/'initial',cell/'visual',crop,emitter)
                                final=Path(visual['folder']);measured=read(final/'evaluation/RESULT.json')
                                commit(page,arm+'F1',outcome(final,measured,**{k:v for k,v in visual.items() if k not in ('status','folder')}))
                                outputs=offline_arms(final,cell/'postprocess',entry,emitter)
                                commit(page,gc+'FULL',outcome(outputs['full'],read(outputs['full']/'evaluation/RESULT.json')))
                                if gc=='G1C1':
                                    for a,b in [('NO_ADAPT','minus_orientation'),('NO_LAYOUT_REPAIR','minus_feedback'),('GENERATED','raw')]:commit(page,a,outcome(outputs[b],read(outputs[b]/'evaluation/RESULT.json')))
                                    commit(page,'V',outcome(cell/'initial',read(cell/'initial/evaluation/RESULT.json')) if gen['all_stages_first'] else dict(status='failed',error='FIRST_RESPONSE_STRUCTURAL_FAILURE',render_folder=None,metrics=None))
                            else:
                                # Prompt cache preserves exact initial input across resume.
                                template=cell/'PROMPT.json'
                                if template.exists():body,bindings=read(template)
                                else:
                                    cell.mkdir(parents=True,exist_ok=True);body,bindings=curated(model,entry,ev,original,cell,crop);save(template,[body,bindings])
                                gen=generate_code(c,page,body,bindings,cell/'initial',entry,emitter)
                                commit(page,arm+'F0',outcome(gen['folder'],gen,all_stages_first=gen['all_stages_first'],structural_corrections=gen['structural_corrections']))
                                visual=visual_code(c,page,body,bindings,gen,cell/'visual',entry,emitter)
                                commit(page,arm+'F1',outcome(visual['folder'],visual,feedback_eligible=visual['feedback_eligible'],feedback_accepted=visual.get('feedback_accepted')))
                        except (TerminalBatch,ContractError) as exc:
                            for a in [arm+'F0',arm+'F1']+([gc+'FULL'] if d else []):
                                if index[page,a]['status']=='not_run':commit(page,a,dict(status='failed',error=str(exc),metrics=None,render_folder=None))
                            save(cell/'TERMINAL.json',dict(error=str(exc),failure_class=type(exc).__name__))
                            if d and gc=='G1C1':
                                for a in ('NO_ADAPT','NO_LAYOUT_REPAIR','GENERATED','V'):
                                    if index[page,a]['status']=='not_run':commit(page,a,dict(status='failed',error='UPSTREAM_DSL_UNAVAILABLE:'+str(exc),render_folder=None,metrics=None))
                for raw_on in (False,True):
                    a='B2' if raw_on else 'B0';b='B3' if raw_on else 'B1';budget='B5' if raw_on else 'B4'
                    if index[page,budget]['status']!='not_run':continue
                    progress(page,a);cell=root/a/('page-'+page);c=NamedClient(client,a);entry=original
                    body,bindings=baseline(model,entry,raw[page],raw_on)
                    try:
                        gen=generate_code(c,page,body,bindings,cell/'initial',entry,emitter)
                        commit(page,a,outcome(gen['folder'],gen,all_stages_first=gen['all_stages_first'],structural_corrections=gen['structural_corrections']))
                        visual=visual_code(c,page,body,bindings,gen,cell/'visual',entry,emitter)
                        commit(page,b,outcome(visual['folder'],visual,feedback_eligible=visual['feedback_eligible'],feedback_accepted=visual.get('feedback_accepted')))
                        latest=visual;ceiling=2*(math.ceil(len(entry['preflight']['groups'])/12)+math.ceil(len(entry['preflight']['groups'])/3))
                        used=1+gen['structural_corrections']+int(visual['feedback_eligible'])
                        for i in range(used+1,ceiling+1):
                            if not available(latest):break
                            req,imgs=feedback(body,bindings,latest['text'],Path(latest['folder'])/'render/GeneratedScreen.png','TSX JSON object')
                            attempt=code_attempt(c,page,f'budget-{i:02d}',req,imgs,cell/f'budget-{i:02d}',entry,emitter)
                            if available(attempt):latest=attempt
                        commit(page,budget,outcome(latest['folder'],latest,logical_ceiling=ceiling,selection='latest structurally renderable, no metric selection'))
                    except TerminalBatch as exc:
                        for arm in (a,b,budget):
                            if index[page,arm]['status']=='not_run':commit(page,arm,dict(status='failed',error=str(exc),render_folder=None,metrics=None))
                if index[page,'T']['status']=='not_run':
                    full=index[page,'G1C1FULL'];progress(page,'T')
                    if full['status']!='success':commit(page,'T',dict(status='failed',error='UPSTREAM_DSL_UNAVAILABLE',render_folder=None,metrics=None))
                    else:
                        source=Path(full['render_folder']);dsl=read(source/'unified-dsl.json')
                        body,bindings=code_body(model,'BACKEND MAPPING ONLY. There is no screenshot or OCR. Implement exactly this executable DSL, retaining hierarchy, content, style and canvas background. Do not redesign. DSL='+json.dumps(dsl,ensure_ascii=False),[])
                        c=NamedClient(client,'T');dest=root/'T'/('page-'+page)
                        try:
                            result=code_attempt(c,page,'mapping-v1',body,bindings,dest,original,emitter)
                            commit(page,'T',outcome(dest,result,upstream_dsl_sha256=sha(source/'unified-dsl.json')))
                        except TerminalBatch as exc:commit(page,'T',dict(status='failed',error=str(exc),render_folder=None,metrics=None))
            repeats(client,model,protocol,sources,variants,evidence,raw,gold,progress)
            state.update(status='generation_and_renders_complete_pending_metrics',pid=None)
        except Exception as exc:
            state.update(status='stopped',error=type(exc).__name__+':'+str(exc),pid=None)
            save(root/'RUN_STOP.json',dict(state,traceback=traceback.format_exc()));raise
        finally:
            save(root/'PROGRESS.json',state);client.close()


def repeats(client,model,protocol,sources,variants,evidence,raw,gold,progress):
    root=N/model
    for repeat in (1,2):
        for page in protocol['repeated_pages']:
            entry=sources[page];ev=evidence[page]['G1'];emitter=Emitter(gold[page],root/'expo',port=8291+MODELS.index(model))
            for name in ('FULL','B2'):
                arm=f'R{repeat}-{name}';dest=root/arm/('page-'+page);receipt=dest/'REPEAT_RESULT.json'
                if receipt.exists():continue
                progress(page,arm);dest.mkdir(parents=True,exist_ok=True);c=NamedClient(client,arm)
                try:
                    if name=='FULL':
                        gen=generate_dsl(c,model,page,entry,ev,entry,dest/'initial',True)
                        r=measure(dest/'initial',entry,emitter,True)
                        if not available(r):raise TerminalBatch('INITIAL_RENDER_FAILED')
                        visual=visual_dsl(c,model,page,entry,ev,entry,dest/'initial',dest/'visual',True,emitter)
                        result=offline_arms(visual['folder'],dest/'postprocess',entry,emitter)['full']
                        value=outcome(result,read(result/'evaluation/RESULT.json'),all_stages_first=gen['all_stages_first'])
                    else:
                        body,bindings=baseline(model,entry,raw[page],True)
                        gen=generate_code(c,page,body,bindings,dest/'initial',entry,emitter)
                        value=outcome(gen['folder'],gen,all_stages_first=gen['all_stages_first'])
                except (TerminalBatch,ContractError) as exc:value=dict(status='failed',error=str(exc),render_folder=None,metrics=None)
                save(receipt,dict(model=model,page=page,arm=arm,repeat_index=repeat,**value))


if __name__=='__main__':
    import sys
    if sys.argv[1]=='prepare':prepare()
    else:run(sys.argv[1])
