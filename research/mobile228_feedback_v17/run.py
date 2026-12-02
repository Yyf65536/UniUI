"""Frozen v17, same-model228 extension; immutable85 reuse and fresh legacy143."""
import os,sys,math,time,fcntl,subprocess,traceback,shutil
from pathlib import Path
from copy import deepcopy
from .common import *
from .window import Client,require_dispatch,END,WindowClosed
from viewport_v3_live.client import StopRun,TerminalBatch
from viewport_v3.errors import ContractError
from mobile85_feedback_v17.engine import generate_dsl,measure,available,NamedClient,code_attempt
from mobile_feedback_v17.render import Emitter as FrozenEmitter
from mobile_feedback_v17.pipeline import adapt
from mobile85_feedback_v17.replay import replay as revised_feedback
from mobile_feedback_e2e_v10_runtime1.replay import replay as v10_feedback
from mobile_feedback_v17.transactions import replay as patch_transactions
from mobile_feedback_v2_format.feedback import revise
from viewport_v8.feedback_v6 import replay as deterministic_feedback
from mobile_paper20_v1.prompts import baseline,feedback

PY=ROOT/'.local/perceptual-metrics-venv/bin/python'
PLAN=ROOT/'outputs/mobile-combined-v2-plan-20261115'
TOTAL_CAP=4300
SOURCE_CAP=1144

class Emitter(FrozenEmitter):
    """Scheduling-only semaphore; exact frozen renderer and gates, max3 captures."""
    def measure(self,*args,**kwargs):
        while True:
            for i in range(3):
                lock=(N/f'render-slot-{i}.lock').open('a')
                try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:lock.close();continue
                try:return super().measure(*args,**kwargs)
                finally:fcntl.flock(lock,fcntl.LOCK_UN);lock.close()
            time.sleep(.2)

def generic(receipt):
    from viewport_v2.dsl import groups_native
    from viewport_v4.topology import adapt as topology
    p=receipt['page'];w,h=receipt['native_content_size']
    gs=[dict(name='Complete application viewport',boundingBox=dict(x1=0,y1=0,x2=w,y2=h))]
    return dict(receipt=receipt,review=dict(ocr_path=str(N/'detection/ocr'/f'{p}.json'),ocr_sha256=sha(N/'detection/ocr'/f'{p}.json'),source_only=True),preflight=topology(dict(groups=groups_native(gs,[w,h],receipt['canvas']),native_size=[w,h],canvas=receipt['canvas'],valid=True),{}))

def prepare():
    from PIL import Image,ImageChops
    from html_generation_v5.length_policy_v2 import LADDERS
    assert not (N/'SOURCE_PROTOCOL.json').exists(),'ALREADY_PREPARED'
    require_dispatch();assert read(PRIOR/'FINAL_INTEGRITY_AUDIT.json')['passed']
    history=read(PRIOR/'CLOSURE.json')['artifact_bindings'];assert all(sha(p)==h for p,h in history.items()),'PRIOR_CLOSURE_DRIFT'
    assert read(PLAN/'USER_SELECTION_CONFIRMATION.json')['confirmed_total']==228
    assert read(DATA/'DETECTION_COMPLETE.json')['pages']==228
    cohort=read(DATA/'COHORT.json');assert cohort['pages']==PAGES
    prior={r['page']:r for r in read(PRIOR/'COHORT.json')['receipts']};draft=read(PLAN/'COHORT_DRAFT.json');assert not draft['pixel_duplicates']
    files=[PLAN/'USER_SELECTION_CONFIRMATION.json',PLAN/'COHORT_DRAFT.json',DATA/'COHORT.json',PRIOR/'CLOSURE.json',PRIOR/'metrics/RESULTS.json',DIRECT/'metrics/RESULTS.json',DIRECT/'PROTOCOL.json',N/'AUTHORIZATION.json']
    checks=[]
    for r in cohort['receipts']:
        p=r['page']
        if p in prior:
            assert all(r[k]==prior[p][k] for k in ['source_sha256','native_content_sha256','reference_sha256','canvas','crop_xyxy','transform'])
            r.update(prior[p])
        for key in ['source','native_content','reference']:
            assert sha(r[key])==r[key+'_sha256'];files.append(Path(r[key]))
        with Image.open(r['source']) as src,Image.open(r['native_content']) as native:
            assert ImageChops.difference(src.convert('RGB').crop(tuple(r['crop_xyxy'])),native.convert('RGB')).getbbox() is None
        expected={(1440,2560):96,(1080,1920):48,(1200,2670):120,(2400,5340):240};assert r['crop_xyxy']==[0,expected[tuple(r['source_size'])],*r['source_size']]
        for kind in ['ocr','uied']:
            src=(PRIOR if p in prior else DATA)/'detection'/kind/(p+'.json');dst=N/'detection'/kind/(p+'.json');dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst);files.extend([src,dst])
        vision=Path(r['native_content']).parent/'vision.json';assert vision.exists();files.append(vision)
        checks.append(dict(page=p,exact_crop=True,canvas=r['canvas'],legacy_source_only=int(p)>85))
    cohort.update(selection='User authorized228: fixed85 plus all143 retained legacy sources;35borderline excluded; no performance selection or legacy score reuse',strata={'development20':PAGES[:20],'extension65':PAGES[20:85],'legacy143':NEW})
    save(N/'COHORT.json',cohort);save(N/'VIEWPORT_AUDIT.json',dict(passed=True,rows=checks,new_api_calls=0))
    save(N/'SOURCE_OFFICIAL.json',dict(endpoint='https://api.deepseek.com/chat/completions',wire_model='deepseek-flash',expected_response_model='deepseek-flash'))
    save(N/'OFFICIAL_PROTOCOL.json',read(PRIOR/'OFFICIAL_PROTOCOL.json'))
    old={(r['page'],r['arm']):r for r in read(DIRECT/'metrics/RESULTS.json')['rows']}
    reused=[dict(r,result_origin='reused_frozen85_v17') for r in read(PRIOR/'metrics/RESULTS.json')['rows']]
    reused += [dict(old[p,a],result_origin='reused_archived_direct85') for p in PAGES[:85] for a in ARMS[:3]]
    assert len(reused)==595
    save(N/'REUSED_ROWS.json',reused)
    matrix=reused+[dict(model=MODEL,page=p,arm=a,status='not_run',metrics=None,render_folder=None,first_generation_success=None,result_origin='fresh_legacy143') for p in NEW for a in ARMS]
    save(N/'MATRIX.json',matrix)
    files += [N/(s+'.json') for s in ['COHORT','VIEWPORT_AUDIT','SOURCE_OFFICIAL','OFFICIAL_PROTOCOL','REUSED_ROWS']]
    # Verify historic closures above; bind their immutable manifest hashes plus all
    # implementation dependencies directly. Do not rehash old candidate rasters per call.
    bindings={p:h for p,h in read(PRIOR/'PROTOCOL.json')['input_bindings'].items() if '/research/' in p or '/src/' in p or '/scripts/' in p or '/renderers/' in p or str(GUI) in p}
    for p,h in bindings.items():assert sha(p)==h,p
    files+=list(Path(__file__).parent.glob('*.py'))
    for f in files:bindings[str(f)]=sha(f)
    protocol=dict(run_root=str(N),models=[MODEL],pages=NEW,cohort_pages=PAGES,arms=ARMS,workers=WORKERS,input_bindings=bindings,length_ladders=LADDERS,official_protocol=str(N/'SOURCE_OFFICIAL.json'),logical_cap=1001,physical_cap=SOURCE_CAP,downstream_total_physical_cap=TOTAL_CAP,source_subcap=SOURCE_CAP,sdk_retries=0,deadline=END.isoformat(),method_version='mobile_feedback_v17',frozen_reference=str(PRIOR/'CLOSURE.json'),
        authorization='User2026-11-17 authorizes228 with direct and ablations, same-model comparisons, original results retained, offpeak until09:00 only.',
        primary_arms=['full','image_only','raw_perception','raw_perception_budget','no_visual_feedback'],auxiliary_checkpoints=['previous_feedback','feedback_v10'],
        arms_definition=dict(full='Exact frozen v17 grouped hierarchical DSL, strict compiler and transaction feedback',image_only='Same archived baseline prompt: screenshot-only direct RN, one initial call without structural correction',raw_perception='Same archived baseline prompt: screenshot and complete original OCR/UIED, one initial direct RN call',raw_perception_budget='Same historical ceiling 2*(ceil(groups/12)+ceil(groups/3)); latest renderable visual iteration, no metric selection; not equal actual cost',no_visual_feedback='Same initial grouped DSL and source adaptation, no visual feedback',previous_feedback='Engineering checkpoint; not a separate formal ablation',feedback_v10='Engineering checkpoint; not a separate formal ablation'),
        dispatch_order='Source143, then full/no-feedback/checkpoints plus two direct initials per page; then bounded raw-direct visual iterations for143. Reused85 fixed incl failures, no retries.',
        first_success='Report initial DSL stages without structural correction separately from source failure, rendering and geometry. Per-physical retry/length counts available from ledger.',
        constraints='No frozen code/schema/metric relaxation, no content removal, no quality rerolls. 1 structural correction per DSL stage. Direct initial no structural correction as prior85. Explicit output length uses unchanged ladder; provider stops stop all.',
        reporting='1596 cells across7 arms,1140 primary-five cells. Failed/not_run distinct; null failure scores, per-metric valid/common n, strata20/65/143/all228. Not heldout. No HTML, othermodels, or further expansion.',created=now())
    save(N/'SOURCE_PROTOCOL.json',protocol)
    save(N/'METHOD_FREEZE.json',dict(method='mobile_feedback_v17',implementation=read(PRIOR/'METHOD_FREEZE.json')['implementation'],runner={str(p):sha(p) for p in Path(__file__).parent.glob('*.py')},created=now()))
    save(N/'HISTORY_AUDIT.json',dict(passed=True,prior_artifacts=len(history),exact_reused_rows=595,legacy143_no_old_scores=True,created=now()))
    save(N/'ACTIVE_HANDOFF.json',dict(status='prepared',pid=None,scope=228,deadline=END.isoformat(),updated=now()))

def prepare_downstream():
    from mobile_source_adapter_v21 import prepare as source_prepare
    from viewport_v8.source_advance_evidence_v3 import inputs,assemble,validated_chunk
    from viewport_v4.common import NODE
    cohort=read(N/'COHORT.json');sources=read(PRIOR/'SOURCES.json');status=read(PRIOR/'SOURCE_STATUS.json');gold=read(PRIOR/'SOURCE_GOLD.json');evidence=read(PRIOR/'SOURCE_ADVANCES.json');raw=read(DIRECT/'RAW_PERCEPTION.json');tasks=[]
    for receipt in [r for r in cohort['receipts'] if r['page'] in NEW]:
        p=receipt['page'];folder=N/'grouping'/p;f=folder/'RESULT.json';result=read(f) if f.exists() else dict(status='not_run',reason='source_not_dispatched_before_stop')
        entry=generic(receipt);status[p]=dict(status=result['status'],failure_phase='source_grouping',upstream=result)
        if result['status']=='success':
            try:
                entry,proof=source_prepare(receipt,N/'detection/ocr'/f'{p}.json',folder/'final/1.json',folder/'group/1.json',folder/'group/1_function.json');save(folder/'SOURCE_ADAPTER_PROOF.json',proof);status[p]=dict(status='success',groups=len(entry['preflight']['groups']))
            except (ValueError,AssertionError,KeyError) as exc:status[p]=dict(status='failed',failure_phase='source_topology_or_coverage',error=type(exc).__name__+':'+str(exc),upstream=result)
        sources[p]=entry;gold[p]=dict(labels=[],controls=[],basis='not manually annotated; not a reported acceptance gate')
        w,h=receipt['native_content_size'];raw[p]=dict(ocr=read(Path(receipt['native_content']).parent/'vision.json'),uied=read(N/'detection/uied'/f'{p}.json'),coordinate_domain='native application viewport; original OCR observations and UIED retained in full',native_size=[w,h],canvas=receipt['canvas'],scale_xy=receipt['transform']['scale_xy'])
        if status[p]['status']=='success':
            for t in inputs(entry):t['id']=p+'/'+t['id'];tasks.append(t)
    for name,value in [('SOURCES',sources),('SOURCE_STATUS',status),('SOURCE_GOLD',gold),('RAW_PERCEPTION',raw),('SOURCE_TEXT_TASKS',tasks)]:save(N/(name+'.json'),value)
    subprocess.run([NODE,str(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'),str(N/'SOURCE_TEXT_TASKS.json'),str(N/'SOURCE_TEXT_MEASUREMENTS.json')],env=dict(os.environ,NODE_PATH=str(ROOT/'renderers/node_modules')),check=True)
    measured=read(N/'SOURCE_TEXT_MEASUREMENTS.json');assert measured['network_attempts']==0;bypage={p:[] for p in NEW}
    for row in measured['rows']:
        p,row['id']=row['id'].split('/',1);bypage[p].append(row)
    for p in NEW:
        if status[p]['status']=='success':evidence[p]=assemble(sources[p],bypage[p],measured['browser_version']);validated_chunk(sources[p],sources[p]['preflight']['groups'],evidence[p])
    save(N/'SOURCE_ADVANCES.json',evidence)
    parent=read(N/'SOURCE_PROTOCOL.json');bindings=dict(parent['input_bindings'])
    for f in [N/'METHOD_FREEZE.json',N/'SOURCE_PROTOCOL.json',N/'RAW_PERCEPTION.json',*N.glob('SOURCE*.json'),*N.glob('grouping/*/final/*.json'),*N.glob('grouping/*/SOURCE_ADAPTER_PROOF.json')]:bindings[str(f)]=sha(f)
    protocol=dict(parent,input_bindings=bindings,official_protocol=str(N/'OFFICIAL_PROTOCOL.json'),logical_cap=3500,physical_cap=TOTAL_CAP,raw_budget_ceiling={p:2*(math.ceil(status[p].get('groups',12)/12)+math.ceil(status[p].get('groups',12)/3)) for p in NEW},source_requests_accounted=True)
    save(N/'PROTOCOL.json',protocol)
    for i in range(WORKERS):
        w=N/'workers'/str(i);w.mkdir(parents=True,exist_ok=True)
        if not (w/'expo').exists():subprocess.run(['cp','-cR',str(PRIOR/'workers'/str(i%3)/'expo'),str(w/'expo')],check=True)

def initial_rows(p):return {a:dict(model=MODEL,page=p,arm=a,status='not_run',metrics=None,render_folder=None,first_generation_success=None,result_origin='fresh_legacy143') for a in ARMS}

def outcome(folder,result,first,**extra):
    good=available(result)
    return dict(status='success' if good else 'failed',render_folder=str(folder) if good else None,metrics=None,first_generation_success=first,typechecked=result.get('typechecked',False),geometry_pass=result.get('geometry_pass'),error=None if good else result.get('errors',result['status']),**extra)

def worker(i,budget=False):
    protocol=read(N/'PROTOCOL.json');assert all(sha(p)==h for p,h in protocol['input_bindings'].items())
    sources,status,gold,evidence,raw=[read(N/(name+'.json')) for name in ['SOURCES','SOURCE_STATUS','SOURCE_GOLD','SOURCE_ADVANCES','RAW_PERCEPTION']]
    w=N/'workers'/str(i);client=Client(w/'client',MODEL,N/'PROTOCOL.json')
    try:
        with (w/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            for p in NEW[i::WORKERS]:
                if (N/'DISPATCH_STOP.json').exists():raise StopRun('PEER_STOP_DRAIN_ONLY')
                cell=N/'pages'/p;cell.mkdir(parents=True,exist_ok=True);partial=cell/'PARTIAL.json';rows=read(partial) if partial.exists() else initial_rows(p)
                if (cell/'ROWS.json').exists():continue
                def commit(a,**r):rows[a].update(r);save(partial,rows)
                def commit_dsl(a,folder,first,gen):commit(a,status='success',render_folder=str(folder),first_generation_success=first,structural_corrections=gen['structural_corrections'],geometry_pass=read(folder/'STRONG_GATE.json')['geometry_check_passed'])
                e=sources[p];emitter=Emitter(gold[p],w/'expo',port=8891+i)
                save(w/'PROGRESS.json',dict(page=p,stage='budget' if budget else 'structured_and_direct',pid=os.getpid(),updated=now()))
                if not budget:
                    if status[p]['status']!='success':
                        for a in STRUCTURED:commit(a,status='failed' if status[p]['status']=='failed' else 'not_run',error=status[p],first_generation_success=False if status[p]['status']=='failed' else None)
                    elif rows['full']['status']=='not_run':
                        c=NamedClient(client,'structured')
                        try:
                            gen=generate_dsl(c,MODEL,p,e,evidence[p],e,cell/'initial',True);result=measure(cell/'initial',e,emitter,True);first=gen['all_stages_first'] and available(result)
                            if not available(result):raise TerminalBatch('INITIAL_RENDER_FAILED')
                            initial=cell/'initial';sh,lo=read(initial/'shallow.json'),read(initial/'local.json');s,l,proof=adapt(sh,lo,e);save(cell/'SOURCE_ADAPTATION.json',proof);nv=initial
                            if (s,l)!=(sh,lo):nv=emitter(cell/'adapted',s,l,e)
                            commit_dsl('no_visual_feedback',nv,first,gen)
                            f,_=deterministic_feedback(nv,cell/'deterministic',e,emit=emitter);patch=revise(c,MODEL,p,e,f,cell/'position-patch',emitter);previous=Path(patch['folder']);commit_dsl('previous_feedback',previous,first,gen)
                            v10=v10_feedback(previous,cell/'v10-feedback',e,emitter);commit_dsl('feedback_v10',v10,first,gen)
                            guarded=patch_transactions(nv,f,cell/'position-patch',cell/'legacy-transactions',e,emitter);final=revised_feedback(guarded,cell/'revised-feedback',e,emitter);commit_dsl('full',final,first,gen)
                        except (ContractError,TerminalBatch) as exc:
                            for a in STRUCTURED:
                                if rows[a]['status']=='not_run':commit(a,status='failed',error=type(exc).__name__+':'+str(exc),failure_phase='generation_schema_or_compile',first_generation_success=False)
                            save(cell/'STRUCTURED_TERMINAL.json',dict(error=str(exc),traceback=traceback.format_exc()))
                    for arm,with_raw in [('image_only',False),('raw_perception',True)]:
                        if rows[arm]['status']!='not_run':continue
                        body,bindings=baseline(MODEL,e,raw[p],with_raw);c=NamedClient(client,arm);dest=cell/arm/'initial'
                        try:r=code_attempt(c,p,'initial',body,bindings,dest,e,emitter);commit(arm,**outcome(dest,r,available(r)))
                        except TerminalBatch as exc:commit(arm,status='failed',error=str(exc),first_generation_success=False)
                    save(cell/'PRIMARY_ROWS.json',list(rows.values()))
                else:
                    arm='raw_perception_budget'
                    if rows[arm]['status']!='not_run':continue
                    if rows['raw_perception']['status']=='failed':commit(arm,status='failed',error='RAW_INITIAL_NOT_RENDERABLE',first_generation_success=False)
                    elif rows['raw_perception']['status']=='success':
                        latest=read(cell/'raw_perception/initial/ATTEMPT.json');body,bindings=baseline(MODEL,e,raw[p],True);c=NamedClient(client,arm);attempts=[];ceiling=protocol['raw_budget_ceiling'][p]
                        for step in range(2,ceiling+1):
                            b,imgs=feedback(body,bindings,latest['text'],Path(latest['folder'])/'render/GeneratedScreen.png','TSX JSON object')
                            try:
                                r=code_attempt(c,p,f'revision-{step:02d}',b,imgs,cell/arm/f'revision-{step:02d}',e,emitter);attempts.append(dict(folder=r['folder'],status=r['status']))
                                if available(r):latest=r
                            except TerminalBatch as exc:attempts.append(dict(status='output_length_ceiling',error=str(exc)));break
                            finally:save(cell/arm/'BUDGET_PROGRESS.json',dict(latest_folder=latest['folder'],attempts=attempts,logical_ceiling=ceiling))
                        commit(arm,**outcome(latest['folder'],latest,True,logical_ceiling=ceiling,attempts=attempts,selection='latest renderable, never scored'))
                if all(r['status']!='not_run' for r in rows.values()):save(cell/'ROWS.json',list(rows.values()))
            save(w/'PROGRESS.json',dict(status='complete',pid=None,budget=budget,updated=now()))
    except WindowClosed as exc:save(w/'PROGRESS.json',dict(status='paused_deadline',reason=str(exc),pid=None,updated=now()))
    except BaseException as exc:
        save(w/'STOP.json',dict(error=type(exc).__name__+':'+str(exc),traceback=traceback.format_exc()));save(N/'DISPATCH_STOP.json',dict(error=type(exc).__name__+':'+str(exc),worker=i,updated=now()));raise
    finally:client.close()

def collect():
    ix={(r['page'],r['arm']):r for r in read(N/'MATRIX.json')}
    for f in N.glob('pages/*/PARTIAL.json'):
        for r in read(f).values():ix[r['page'],r['arm']]=r
    rows=[ix[p,a] for p in PAGES for a in ARMS];save(N/'MATRIX.json',rows);return rows

def coordinate(phase):
    procs=[]
    for i in range(WORKERS):
        log=(N/f'{phase}-{i}.log').open('x');procs.append(subprocess.Popen([str(GUI/'.venv/bin/python' if phase=='source' else PY),'-u','-m','mobile228_feedback_v17.run',phase,str(i)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT));log.close()
    save(N/'ACTIVE_HANDOFF.json',dict(status=phase,pid=os.getpid(),worker_pids=[p.pid for p in procs],scope=228,new_pages=143,reused_pages=85,deadline=END.isoformat(),updated=now()))
    while any(p.poll() is None for p in procs):
        if any(p.poll() not in (None,0) for p in procs) and not (N/'DISPATCH_STOP.json').exists():save(N/'DISPATCH_STOP.json',dict(error='WORKER_STOP_PRESERVED',phase=phase,updated=now()))
        rows=collect();save(N/'PROGRESS.json',dict(status=phase,closed_sources=len(list(N.glob('grouping/*/RESULT.json'))),closed_rows=sum(r['status']!='not_run' for r in rows),total_rows=len(rows),closed_new_pages=len(list(N.glob('pages/*/ROWS.json'))),updated=now()));time.sleep(10)
    assert all(p.returncode==0 for p in procs),'WORKER_STOP_PRESERVED'

def finish():
    rows=collect();ix={(r['page'],r['arm']):r for r in rows}
    if (N/'SOURCE_STATUS.json').exists():
        for p,v in read(N/'SOURCE_STATUS.json').items():
            if p in NEW and v['status']=='failed':
                for a in STRUCTURED:
                    if ix[p,a]['status']=='not_run':ix[p,a].update(status='failed',error=v,first_generation_success=False)
    events=[__import__('json').loads(line) for line in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()] if (N/'ALL_REQUESTS.jsonl').exists() else []
    for p in NEW:
        for a in ARMS:
            row=ix[p,a]
            stagearm='structured' if a in STRUCTURED else a
            started=[e for e in events if e.get('event')=='started' and e['stage'].startswith('p'+p+'-'+stagearm+'-')]
            if row['status']=='not_run' and started:
                row.update(status='incomplete',failure_phase='deadline_or_stop_after_attempt',attempted_requests=len(started),metrics=None,render_folder=None)
            if a=='raw_perception_budget' and row['status'] in ['not_run','incomplete'] and ix[p,'raw_perception']['status']=='failed':
                row.update(status='failed',error='RAW_INITIAL_NOT_RENDERABLE',first_generation_success=False)
    rows=[ix[p,a] for p in PAGES for a in ARMS];save(N/'MATRIX.json',rows)
    fresh=[r for r in rows if r['page'] in NEW]
    if (N/'SOURCES.json').exists() and any(r['status']=='success' for r in fresh):
        save(N/'METRIC_MANIFEST_NEW143.json',dict(rows=fresh,sources=str(N/'SOURCES.json')))
        from paper_pipeline_v1_1.metrics import run as metrics
        measured=metrics(N/'METRIC_MANIFEST_NEW143.json',N/'metrics-new143')['rows'];ix.update({(r['page'],r['arm']):r for r in measured})
    rows=[ix[p,a] for p in PAGES for a in ARMS];save(N/'metrics/RESULTS.json',dict(rows=rows,scope='228 total;85 exact reused,143 fresh sources; primary5 arms plus2 checkpoints',new_model_pages=143,created=now()))
    binds={str(N/'REUSED_ROWS.json'):sha(N/'REUSED_ROWS.json')}
    if (N/'metrics-new143/RESULTS.json').exists():binds[str(N/'metrics-new143/RESULTS.json')]=sha(N/'metrics-new143/RESULTS.json')
    save(N/'metrics/PROTOCOL.json',dict(inputs=binds,metrics_count=14,old_scores_reused_exactly=True))
    save(N/'PROGRESS.json',dict(status='complete_pending_audit' if all(r['status'] in ['success','failed'] for r in rows) else 'paused_pending_audit',closed_rows=sum(r['status']!='not_run' for r in rows),total_rows=len(rows),updated=now()))

def run():
    with (N/'coordinator.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);assert not (N/'ALL_REQUESTS.jsonl').exists(),'DO_NOT_DUPLICATE_OR_RESTART'
        try:
            require_dispatch();coordinate('source');prepare_downstream();require_dispatch();coordinate('worker');require_dispatch();coordinate('budget')
        except WindowClosed as exc:save(N/'DEADLINE_STOP.json',dict(reason=str(exc),updated=now()))
        except BaseException as exc:save(N/'RUN_STOP.json',dict(error=type(exc).__name__+':'+str(exc),traceback=traceback.format_exc(),updated=now()));raise
        finally:finish()

if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='prepare':N.mkdir(parents=True,exist_ok=True);prepare()
    elif mode=='execute':run()
    elif mode=='source':
        try:
            from .group import run as group_run
            group_run(int(sys.argv[2]))
        except WindowClosed as exc:save(N/('SOURCE_PROGRESS-'+sys.argv[2]+'.json'),dict(status='paused_deadline',pid=None,reason=str(exc),updated=now()))
        except BaseException as exc:save(N/'DISPATCH_STOP.json',dict(error=str(exc),phase='source',updated=now()));raise
    else:worker(int(sys.argv[2]),budget=mode=='budget')
