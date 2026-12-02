"""Fresh DeepSeek source plans and frozen V11 generation, without control tuning."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import argparse,fcntl,json,subprocess,os
from datetime import datetime,timezone
from viewport_v4.common import ROOT,read,save,sha
from viewport_v3_live.client import StopRun,TerminalBatch
from paper_pipeline_v1.requests import request as plan_request
from paper_pipeline_v1.clients import verify_release
from paper_pipeline_v1.stage import validate_response
from viewport_v8.correction_context_v1 import build as correction_context
from uniui.fullpage_metrics import load_srgb
from paper_pipeline_html_v1 import generation_v2 as base
from html_generation_v5.ablation_inputs_v1 import build,decode,enable_typography
from html_generation_v5.compositor_v11 import enable as enable_compositor
from html_generation_v5.color_diagnostics_v11 import diagnostics
from html_generation_v5.image_only_baseline_v1 import request as image_request,decode as decode_html,render
from html_generation_v5.raw_perception_baseline_v1 import request as raw_request
from html_generation_v5.ablation_controls_v2 import feedback_request
from .prepare import MODEL,NODE
from .source_recovery import OUT
from .client import Client


def freeze():
    assert read(OUT/'offline/RESULT.json')['status']=='passed'
    client_proof=read(OUT/'offline/CLIENT_CHECKS.json');assert client_proof['status']=='passed'
    assert all(sha(f)==h for f,h in client_proof['bindings'].items())
    p=read(OUT/'RUN_PROTOCOL.json')
    for f in Path(__file__).parent.glob('*.py'):p['input_bindings'][str(f)]=sha(f)
    p['input_bindings'][str(OUT/'RUN_PROTOCOL.json')]=sha(OUT/'RUN_PROTOCOL.json')
    p['input_bindings'][str(OUT/'offline/CLIENT_CHECKS.json')]=sha(OUT/'offline/CLIENT_CHECKS.json')
    p.update(execution='DeepSeek fresh shallow and local stages; original controls unchanged. Source preparation is versioned; no historical final outputs reused.',
        model_concurrency=3,representation_arms=['dsl'],backend_mapping_experiment=False,
        source_unassigned_line_audit=str(OUT/'coverage-v1/AUDIT.json'))
    path=OUT/'EXECUTION_PROTOCOL.json'
    if path.exists():assert read(path)==p
    else:save(path,p)
    return path


def accepted_plan(case,folder,manifest):
    f=folder/'RESULT.json'
    if f.exists():return read(f)
    client=Client(folder,MODEL,manifest);repair=None;entry=case['entry'];page=entry['receipt']['page']
    result=dict(status='failed',reason='shallow_structural_correction_exhausted')
    try:
        for attempt in (1,2):
            body,images=plan_request(MODEL,'shallow',entry,entry['preflight']['groups'],[('source viewport',Path(entry['receipt']['reference']))],repair=repair)
            text,_=client.call(f'p{page}-shallow1-v{attempt}',body,images)
            (folder/f'v{attempt}.txt').write_text(text)
            value,report=validate_response(text,'shallow',entry,entry['preflight']['groups'])
            save(folder/f'v{attempt}.VALIDATION.json',report)
            if report['pipeline_valid']:
                save(folder/'SHALLOW.json',report['canonical']);result=dict(status='accepted',attempt=attempt,shallow=str(folder/'SHALLOW.json'));break
            repair=correction_context(text,value,report['issues'])
    except (StopRun,TerminalBatch) as error:result=dict(status='failed',reason=str(error))
    finally:client.close()
    save(f,result);return result


def local_first(case,group,folder,manifest):
    f=folder/'FIRST.json'
    if f.exists():return read(f)
    client=Client(folder,MODEL,manifest);repair=None;page=case['entry']['receipt']['page'];gid=group['id']
    result=dict(status='failed',reason='local_structural_correction_exhausted')
    try:
        for attempt in (1,2):
            body,images,sh=build(MODEL,case,group,'dsl',repair)
            text,_=client.call(f'p{page}-dsl{gid}-v{attempt}',body,images);(folder/f'v{attempt}.txt').write_text(text)
            value,report=decode(text,body,case,group,sh,'dsl');save(folder/f'v{attempt}.VALIDATION.json',report)
            if value is not None:
                result=dict(status='accepted',attempt=attempt,canonical=value,payload=json.loads(text));break
            repair=dict(previous_output=text,errors=report['issues'])
    except (StopRun,TerminalBatch) as error:result=dict(status='failed',reason=str(error))
    finally:client.close()
    save(f,result);print('LOCAL',page,gid,result['status'],flush=True);return result


def emit_stage(case,values,folder):
    f=folder/'RESULT.json';folder.mkdir(parents=True,exist_ok=True)
    if f.exists():return read(f)
    if any(v['status']!='accepted' for v in values):
        result=dict(status='failed',reason='group_failure')
    else:
        try:
            entry=case['entry'];image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True)
            groups=entry['preflight']['groups'];back=base.surface(image,groups)
            paint=dict(closed=back,planes=[] if back else base.planes(image,groups),surround=base.surround_color(image) if back else None)
            local=dict(locals=[item for v in values for item in v['canonical']['locals']])
            initial=base.HtmlEmitter(NODE)(folder/'rendered',read(case['shallow']),local,entry)
            result=base.dsl_emit(folder,initial,entry,paint,image,NODE,False);result['initial_folder']=str(initial)
        except (ValueError,AssertionError,KeyError,subprocess.SubprocessError) as error:
            result=dict(status='failed',reason=type(error).__name__+':'+str(error))
    save(f,result);return result


def full(case,page_root,manifest):
    first_plan=accepted_plan(case,page_root/'shallow',manifest)
    if first_plan['status']!='accepted':
        for arm in ['raw','generated','full']:save(page_root/arm/'RESULT.json',dict(status='failed',reason='shallow_failure',detail=first_plan))
        return
    case=deepcopy(case);case['shallow']=first_plan['shallow'];entry=case['entry'];groups=entry['preflight']['groups'];page=entry['receipt']['page']
    first=[local_first(case,g,page_root/'groups'/g['id'],manifest) for g in groups]
    initial=emit_stage(case,first,page_root/'raw')
    if initial['status']=='rendered':
        df=page_root/'raw/CONSTRAINTS.json'
        if not df.exists():save(df,diagnostics(case,Path(initial['folder'])/'render/GeneratedScreen.png',page_root/'raw/ocr',NODE))
        deviations=read(df)['groups']
    else:deviations={}
    revised=[]
    for g,value in zip(groups,first,strict=True):
        folder=page_root/'groups'/g['id'];f=folder/'FINAL.json'
        if f.exists():revised.append(read(f));continue
        result=deepcopy(value);result['correction_attempted']=False
        errors=deviations.get(g['id'],[])
        if value['status']=='accepted' and value['attempt']==1 and initial['status']=='rendered' and errors:
            client=Client(folder,MODEL,manifest)
            try:
                repair=dict(previous_output=value['payload'],source_geometry_deviations=errors,coordinate_units='viewport xyxy',score_used=False)
                body,images,sh=build(MODEL,case,g,'dsl',repair,Path(initial['folder'])/'render/GeneratedScreen.png')
                result['correction_attempted']=True
                text,_=client.call(f"p{page}-dsl{g['id']}-geometry-v2",body,images);(folder/'geometry.txt').write_text(text)
                updated,report=decode(text,body,case,g,sh,'dsl');save(folder/'GEOMETRY_VALIDATION.json',report)
                result['correction_valid']=updated is not None
                if updated is not None:result.update(canonical=updated,payload=json.loads(text))
            except (StopRun,TerminalBatch) as error:result['correction_error']=str(error)
            finally:client.close()
        save(f,result);revised.append(result)
    generated=emit_stage(case,revised,page_root/'generated');folder=page_root/'full';f=folder/'RESULT.json'
    if f.exists():return
    folder.mkdir(exist_ok=True);result=dict(status='blocked',reason=generated.get('reason'))
    if generated['status']=='rendered':
        try:
            image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True);back=base.surface(image,groups)
            paint=dict(closed=back,planes=[] if back else base.planes(image,groups),surround=base.surround_color(image) if back else None)
            shared=base.full_one(folder/'mobile-feedback',Path(generated['initial_folder']),entry,NODE)
            final,history=base.feedback(Path(shared['folder']),folder/'source-feedback',entry,image,base.HtmlEmitter(NODE))
            result=base.dsl_emit(folder,final,entry,paint,image,NODE,True);result.update(history=history,shared_feedback=shared['history'])
        except (ValueError,AssertionError,KeyError,subprocess.SubprocessError) as error:result=dict(status='failed',reason=type(error).__name__+':'+str(error))
    save(f,result);print('FULL',page,result['status'],result.get('ssim'),flush=True)


def controls(case,page_root,manifest,inputs,sources):
    entry=case['entry'];page=entry['receipt']['page'];cap=read(manifest)['per_page_downstream_cap'][page]
    for arm in ['image_only','raw_perception']:
        folder=page_root/arm;folder.mkdir(exist_ok=True);f=folder/'RESULT.json'
        if f.exists():result=read(f)
        else:
            client=Client(folder,MODEL,manifest)
            try:
                body,images=raw_request(MODEL,inputs[page]) if arm=='raw_perception' else image_request(MODEL,Path(entry['receipt']['reference']),entry['receipt']['canvas'])
                text,_=client.call(f'p{page}-{arm}-v1',body,images);(folder/'response.txt').write_text(text)
                result=render(folder,decode_html(text),entry,NODE)
            except Exception as error:result=dict(status='failed',reason=type(error).__name__+':'+str(error))
            finally:client.close()
            save(f,result)
        print('CONTROL',page,arm,result['status'],result.get('ssim'),flush=True)
        if arm!='raw_perception':continue
        budgetroot=page_root/'raw_perception_budget';budgetroot.mkdir(exist_ok=True)
        if (budgetroot/'RESULT.json').exists():continue
        if result['status']!='rendered':
            save(budgetroot/'RESULT.json',dict(status='blocked',reason='initial_control_failed'));continue
        history=[];client=Client(budgetroot,MODEL,manifest)
        try:
            for index in range(1,cap):
                rf=budgetroot/f'round-{index}';rf.mkdir(exist_ok=True)
                if (rf/'RESULT.json').exists():new=read(rf/'RESULT.json')
                else:
                    body,images=feedback_request(MODEL,page,arm,result,inputs,sources)
                    text,_=client.call(f'p{page}-raw-feedback{index}',body,images);(rf/'response.txt').write_text(text)
                    try:new=render(rf,decode_html(text),entry,NODE)
                    except Exception as error:new=dict(result,correction_status='failed',correction_error=type(error).__name__+':'+str(error),fallback_to=result['folder'])
                    save(rf/'RESULT.json',new)
                result=new;history.append(str(rf/'RESULT.json'))
                if index==1:save(page_root/'raw_perception_feedback/RESULT.json',result)
                print('CONTROL_REVISION',page,index,'of',cap-1,result.get('ssim'),flush=True)
            save(budgetroot/'RESULT.json',dict(result,history_files=history,completed_logical_ceiling=cap))
        except (StopRun,TerminalBatch) as error:save(budgetroot/'RESULT.json',dict(status='failed',reason=str(error),history_files=history))
        finally:client.close()


def run(pages,mode):
    manifest=freeze();p=read(manifest);assert set(pages)<=set(p['pages'])
    verify_release(p['release_manifest'],p['release_sha256'])
    assert all(sha(f)==h for f,h in p['input_bindings'].items())
    cases=read(p['sources']);inputs=read(p['raw_inputs']);sources={pg:c['entry'] for pg,c in cases.items()}
    enable_typography();enable_compositor()
    with (OUT/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        active=dict(status='running',pid=os.getpid(),pages=pages,mode=mode,protocol=str(manifest),started_utc=datetime.now(timezone.utc).isoformat())
        save(OUT/'ACTIVE_RUN.json',active)
        def one(page):
            root=OUT/MODEL/f'page-{page}';root.mkdir(parents=True,exist_ok=True)
            if mode in ['all','full']:full(cases[page],root,manifest)
            if mode in ['all','controls']:controls(cases[page],root,manifest,inputs,sources)
        try:
            with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(one,pages))
        except BaseException as error:
            save(OUT/'ACTIVE_RUN.json',dict(active,status='stopped_exception',exception=type(error).__name__,finished_utc=datetime.now(timezone.utc).isoformat()));raise
        save(OUT/'ACTIVE_RUN.json',dict(active,status='batch_closed',finished_utc=datetime.now(timezone.utc).isoformat()))
    print('BATCH_DONE',pages,mode,flush=True)


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--pages',nargs='+');a.add_argument('--mode',choices=['all','full','controls'],default='all');a.add_argument('--freeze-only',action='store_true');v=a.parse_args()
    if v.freeze_only:print(freeze())
    else:run(v.pages or read(OUT/'COHORT.json')['pilot_pages'],v.mode)
