"""Resumable, paired generation on a frozen twenty-page cohort."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess
from threading import BoundedSemaphore, Event

from paper_pipeline_v1.clients import ScopedClient,verify_release
from .clients_v20 import OfficialClient,LegacyClient
from viewport_v4.common import ROOT,read,save,sha
from viewport_v8.probe import system_proxy
from viewport_v3_live.client import StopRun,TerminalBatch
from uniui.fullpage_metrics import load_srgb
from paper_pipeline_html_v1 import generation_v2 as base
from .color_diagnostics_v11 import diagnostics
from .compositor_v11 import enable as enable_compositor
from .method_v22_packed import enable_typography,build,decode

MODELS=['gpt-5.6-luna','glm-5.3-flash','deepseek-v4.1-flash']
ARMS=['raw','generated','full','direct_initial','direct_groups']


def prepare(inputs,output):
    prior=read(ROOT/'outputs/html20-v11-matched-20261110/PROTOCOL.json')
    assert all(sha(f)==h for f,h in prior['input_bindings'].items())
    evidence=read(inputs/'generation-evidence/BINDINGS.json')
    assert all(sha(f)==h for f,h in evidence.items())
    bindings=dict(prior['input_bindings']);bindings.update(evidence)
    compatibility=ROOT/'outputs/html-v22-joint-typography-compatibility-20261110/RESULT.json'
    tables=ROOT/'outputs/html-v22-evidence-tables-20261110/RESULT.json'
    retries=ROOT/'outputs/html-v20-retry-check-20261110/RESULT.json'
    for proof in (compatibility,tables,retries):
        assert read(proof)['status']=='passed'
        assert all(sha(f)==h for f,h in read(proof)['bindings'].items())
    for name in ['runner_v22.py','method_v22.py','method_v22_packed.py','evidence_tables_v22.py','probe_evidence_tables_v22.py','prepare_fonts_v22.py','measure_fonts_v22.cjs','compiler_native_v2.py','clients_v20.py','probe_joint_typography_v22.py','check_joint_typography_v22.cjs','probe_retries_v20.py']:
        f=Path(__file__).with_name(name);bindings[str(f.resolve())]=sha(f)
    for f in (compatibility,tables,retries):bindings[str(f)]=sha(f)
    cases=read(inputs/'generation-evidence/SOURCES.json')
    protocol=deepcopy(prior)
    protocol.update(authorization_reference='User2026-11-10 continued optimization, paid matched validation on fixed20 and API retry-first policy.',
        input_bindings=bindings,sources=str(inputs/'generation-evidence/SOURCES.json'),
        group_physical_cap=6,logical_generation_slots_per_group=2,transport_attempts_per_slot=3,
        page_physical_cap={p:6*len(c['entry']['preflight']['groups']) for p,c in cases.items()},
        retry_policy='Both arms: connection/timeouts, stream deadline or missing final stream response,408/409/429 and500/502/503/504 retry identical payload at most3 physical attempts per logical call;5/15 seconds or longer Retry-After. Two logical outputs per group, structural correction consumes visual slot. All failed attempts count. Explicit quota/permission/policy errors stop; no output-quality resampling.',
        method='V22 integrates the V20 shared surface/positive-text-line-box contract with V21 source-only ink geometry and a measured light-weight/ink-height font table. Same4 generic families; add100/300 alongside400/600 and measured glyph height at16px. Repeated perception records are losslessly factored into common fields and table rows; every original value and precision is preserved, with identical decoding guidance in both arms. Output DSL/HTML schemas remain ordinary uncompressed payloads. Both arms receive identical source/font evidence before generation. No source font classifier or generated text/style rewrite. Same2 logical outputs, symmetric3-attempt transport policy, V11 compositor and Mobile full feedback. Fresh paired generation; no old failed output is relabeled.',
        cohort_use='Fixed20 remain development. Begin same1492/1963/2818 pilot; no expansion until predeclared pilot gate and visual review. Prior frozen results unchanged.',
        budget_change='V11 2 physical attempts becomes2 logical output slots with up to3 transient physical attempts each on both arms; output ceilings remainLuna16K/GLM16K/DeepSeek32K. Actual request/token counts may differ.')
    output.mkdir(exist_ok=False);save(output/'PROTOCOL.json',protocol)


def run(output,node,pages,models,initial_dsl_only=False):
    enable_typography();enable_compositor()
    path=output/'PROTOCOL.json';protocol=read(path);digest=sha(path)
    assert set(pages)<=set(protocol['pages']) and set(models)<=set(protocol['models'])
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    verify_release(protocol['release_manifest'],protocol['release_sha256'])
    cases=read(protocol['sources']);slots={m:BoundedSemaphore(3) for m in models};proxy=system_proxy();emit=base.HtmlEmitter(node)
    stopped={m:Event() for m in models}

    def client_for(folder,model,lock):
        if model.startswith('gpt-'):raw=OfficialClient(folder,model,6,proxy)
        else:raw=LegacyClient(folder,model,6)
        return ScopedClient(raw,lock,path,digest,protocol,model,'full')

    def saved_call(client,folder,tag,body,bindings):
        fingerprint=hashlib.sha256(json.dumps(body,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        receipt=folder/(tag+'.FINGERPRINT.json')
        if receipt.exists():assert read(receipt)['sha256']==fingerprint,'REPLAY_REQUEST_CHANGED'
        else:save(receipt,dict(sha256=fingerprint))
        prior=[e for e in client.events() if e['stage']==tag]
        done=[e for e in prior if e['event']=='completed']
        if done:
            response=read(done[-1]['response_file'])
            assert response['status']=='completed','PRIOR_TERMINAL_RESPONSE'
            expected='deepseek-v4.1-flash-1017' if body['model'].startswith('deepseek') else body['model']
            assert response['model']==expected,'PRIOR_RESPONSE_MODEL_MISMATCH'
            assert not any(c.get('type')=='refusal' for block in response.get('output',[]) for c in block.get('content',[])),'PRIOR_REFUSAL'
            text=''.join(c['text'] for block in response['output'] for c in block.get('content',[]) if c['type']=='output_text')
            return text
        if prior:
            started={e['request_id'] for e in prior if e['event']=='started'}
            failed={e['request_id'] for e in prior if e['event']=='failed'}
            if started!=failed or not all(e.get('retryable') for e in prior if e['event']=='failed'):
                raise StopRun('PRIOR_UNCERTAIN_OR_NONRETRYABLE_REQUEST')
        with slots[body['model']]:
            if stopped[body['model']].is_set():raise StopRun('MODEL_PROVIDER_BLOCKED_AFTER_RETRIES')
            try:text,_=client.call(tag,body,bindings)
            except StopRun:
                stopped[body['model']].set()
                raise
        return text

    def group_first(model,page,arm,index):
        case=cases[page];group=case['entry']['preflight']['groups'][index-1];gid=group['id']
        folder=output/model/'groups'/page/arm/gid;folder.mkdir(parents=True,exist_ok=True)
        result_path=folder/'FIRST.json'
        if result_path.exists():return read(result_path)
        correction=None;result=dict(status='failed',reason='structural_correction_exhausted')
        with (folder/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);client=client_for(folder,model,lock)
            try:
                for attempt in (1,2):
                    body,bindings,shallow=build(model,case,group,arm,correction)
                    tag=f'p{page}-{arm}{index}-v{attempt}'
                    text=saved_call(client,folder,tag,body,bindings)
                    (folder/f'v{attempt}.txt').write_text(text)
                    value,validation=decode(text,body,case,group,shallow,arm)
                    save(folder/f'v{attempt}.VALIDATION.json',validation)
                    if value is not None:
                        result=dict(status='accepted',canonical=value,payload=json.loads(text),attempt=attempt);break
                    correction=dict(previous_output=text,errors=validation['issues'])
            except (StopRun,TerminalBatch) as error:result=dict(status='failed',reason=str(error))
            finally:
                result['physical_calls']=sum(e['event']=='started' for e in client.events());result['logical_calls']=len({e['stage'] for e in client.events() if e['event']=='started'})
                save(result_path,result);client.close()
        print(model,page,gid,arm,result['status'],result['physical_calls'],flush=True)
        return result

    tasks=[(m,p,a,i+1) for p in pages for i,_ in enumerate(cases[p]['entry']['preflight']['groups']) for m in models for a in (('dsl',) if initial_dsl_only else ('dsl','html'))]
    with ThreadPoolExecutor(max_workers=18) as pool:
        futures=[pool.submit(group_first,*t) for t in tasks]
        for future in as_completed(futures):future.result()

    def page_render(model,page,arm,phase):
        case=cases[page];entry=case['entry'];groups=entry['preflight']['groups']
        label=('raw' if arm=='dsl' else 'direct_initial') if phase=='FIRST' else ('generated' if arm=='dsl' else 'direct_groups')
        folder=output/model/label/f'page-{page}';folder.mkdir(parents=True,exist_ok=True)
        if (folder/'RESULT.json').exists():
            result=read(folder/'RESULT.json')
            if phase=='FIRST' and result['status']=='rendered' and not (folder/'CONSTRAINTS.json').exists():
                save(folder/'CONSTRAINTS.json',diagnostics(case,Path(result['folder'])/'render/GeneratedScreen.png',folder/'ocr',node))
            return result
        values=[read(output/model/'groups'/page/arm/g['id']/(phase+'.json')) for g in groups]
        failed=[g['id'] for g,v in zip(groups,values) if v['status']!='accepted']
        if failed:result=dict(status='failed',reason='group_failure',groups=failed)
        else:
            try:
                image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True)
                backdrop=base.surface(image,groups);paint=dict(closed=backdrop,planes=[] if backdrop else base.planes(image,groups),surround=base.surround_color(image) if backdrop else None)
                shallow=read(case['shallow'])
                if arm=='dsl':
                    locals_=[item for v in values for item in v['canonical']['locals']]
                    initial=emit(folder/'rendered',shallow,dict(locals=locals_),entry)
                    result=base.dsl_emit(folder,initial,entry,paint,image,node,False);result['initial_folder']=str(initial)
                else:
                    html_groups={gid:item for v in values for gid,item in v['canonical'].items()}
                    html,changes=base.direct_compose(shallow,html_groups,entry,paint,image)
                    result=dict(status='rendered',folder=str(folder),ssim=base.render(folder,html,entry,node),paint=changes)
            except (ValueError,AssertionError,KeyError,subprocess.SubprocessError) as error:result=dict(status='failed',reason=type(error).__name__+':'+str(error))
        save(folder/'RESULT.json',result);print(model,page,label,result['status'],result.get('ssim'),flush=True)
        if phase=='FIRST' and result['status']=='rendered':
            save(folder/'CONSTRAINTS.json',diagnostics(case,Path(result['folder'])/'render/GeneratedScreen.png',folder/'ocr',node))
        return result

    with ThreadPoolExecutor(max_workers=3) as pool:
        futures=[pool.submit(page_render,m,p,a,'FIRST') for p in pages for m in models for a in (('dsl',) if initial_dsl_only else ('dsl','html'))]
        for future in as_completed(futures):future.result()

    if initial_dsl_only:
        print('INITIAL_DSL_PILOT_COMPLETE',pages,models,flush=True)
        return

    def group_correct(model,page,arm,index):
        case=cases[page];group=case['entry']['preflight']['groups'][index-1];gid=group['id']
        folder=output/model/'groups'/page/arm/gid
        if (folder/'FINAL.json').exists():return
        first=read(folder/'FIRST.json');result=deepcopy(first);result['correction_attempted']=False
        parent=output/model/('raw' if arm=='dsl' else 'direct_initial')/f'page-{page}'
        capture=read(parent/'RESULT.json')
        if first['status']=='accepted' and first.get('logical_calls',2)==1 and first['attempt']==1 and capture['status']=='rendered':
            errors=read(parent/'CONSTRAINTS.json')['groups'][gid]
            if errors:
                with (folder/'process.lock').open('a') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);client=client_for(folder,model,lock)
                    try:
                        repair=dict(previous_output=first['payload'],source_geometry_deviations=errors,coordinate_units='viewport xyxy',score_used=False)
                        body,bindings,shallow=build(model,case,group,arm,repair,Path(capture['folder'])/'render/GeneratedScreen.png')
                        result['correction_attempted']=True
                        text=saved_call(client,folder,f'p{page}-{arm}{index}-geometry-v2',body,bindings)
                        (folder/'geometry.txt').write_text(text)
                        value,validation=decode(text,body,case,group,shallow,arm)
                        save(folder/'GEOMETRY_VALIDATION.json',validation)
                        result['correction_valid']=value is not None
                        if value is not None:result.update(canonical=value,payload=json.loads(text))
                    except (StopRun,TerminalBatch) as error:result['correction_error']=str(error)
                    finally:
                        result['physical_calls']=sum(e['event']=='started' for e in client.events());result['logical_calls']=len({e['stage'] for e in client.events() if e['event']=='started'});client.close()
        assert result['physical_calls']<=6
        save(folder/'FINAL.json',result)

    with ThreadPoolExecutor(max_workers=18) as pool:
        futures=[pool.submit(group_correct,*t) for t in tasks]
        for future in as_completed(futures):future.result()
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures=[pool.submit(page_render,m,p,a,'FINAL') for p in pages for m in models for a in (('dsl',) if initial_dsl_only else ('dsl','html'))]
        for future in as_completed(futures):future.result()

    def full(model,page):
        case=cases[page];entry=case['entry'];folder=output/model/'full'/f'page-{page}';folder.mkdir(parents=True,exist_ok=True)
        if (folder/'RESULT.json').exists():return
        original=read(output/model/'generated'/f'page-{page}'/'RESULT.json')
        result=dict(status='blocked',reason=original.get('reason'))
        if original['status']=='rendered':
            try:
                image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True);groups=entry['preflight']['groups']
                backdrop=base.surface(image,groups);paint=dict(closed=backdrop,planes=[] if backdrop else base.planes(image,groups),surround=base.surround_color(image) if backdrop else None)
                shared=base.full_one(folder/'mobile-feedback',Path(original['initial_folder']),entry,node)
                final,history=base.feedback(Path(shared['folder']),folder/'source-feedback',entry,image,emit)
                result=base.dsl_emit(folder,final,entry,paint,image,node,True);result.update(history=history,shared_feedback=shared['history'])
            except (ValueError,AssertionError,KeyError,subprocess.SubprocessError) as error:result=dict(status='failed',reason=type(error).__name__+':'+str(error))
        save(folder/'RESULT.json',result);print(model,page,'full',result['status'],result.get('ssim'),flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(lambda t:full(*t),[(m,p) for p in pages for m in models]))
    summary={}
    for model in protocol['models']:
        rows=[]
        for page in protocol['pages']:
            row=dict(page=page)
            for arm in ARMS:
                file=output/model/arm/f'page-{page}'/'RESULT.json'
                row[arm]=read(file) if file.exists() else dict(status='not_run')
            rows.append(row)
        summary[model]=dict(cells=rows,full_vs_direct=base.paired(rows,'full','direct_groups'),
                            generated_vs_direct=base.paired(rows,'generated','direct_groups'),raw_vs_direct_initial=base.paired(rows,'raw','direct_initial'))
    save(output/'SUMMARY.json',summary)
    print({m:{k:v for k,v in s.items() if k!='cells'} for m,s in summary.items()},flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);p.add_argument('node');p.add_argument('--prepare-inputs',type=Path);p.add_argument('--pages',nargs='+');p.add_argument('--models',nargs='+',default=MODELS)
    p.add_argument('--initial-dsl-only',action='store_true')
    a=p.parse_args();output=a.output.resolve()
    if a.prepare_inputs:prepare(a.prepare_inputs.resolve(),output)
    if a.pages:
        with (output/'run.lock').open('a') as run_lock:
            fcntl.flock(run_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(output,a.node,a.pages,a.models,a.initial_dsl_only)
