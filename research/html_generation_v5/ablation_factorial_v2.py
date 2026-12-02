"""Resumable, paired generation on a frozen twenty-page cohort."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess
from threading import BoundedSemaphore,Event

from paper_pipeline_v1.clients import OfficialClient,LegacyClient,ScopedClient,verify_release
from viewport_v4.common import ROOT,read,save,sha
from viewport_v8.probe import system_proxy
from viewport_v3_live.client import StopRun,TerminalBatch
from uniui.fullpage_metrics import load_srgb
from paper_pipeline_html_v1 import generation_v2 as base
from .color_diagnostics_v11 import diagnostics
from .compositor_v11 import enable as enable_compositor
from .ablation_inputs_v1 import enable_typography,build,decode
from .length_client_v1 import Client
from .length_policy_v1 import LADDERS

MODELS=['gpt-5.6-luna','glm-5.3-flash','deepseek-v4.1-flash']
ARMS=['raw','generated','full','direct_initial','direct_groups']


def prepare(inputs,output):
    assert (inputs/'READY.json').exists()
    prior=read(ROOT/'outputs/html-generation-v2-matched10-20261109/PROTOCOL.json')
    bindings=read(inputs/'generation-evidence/BINDINGS.json')
    assert all(sha(f)==h for f,h in bindings.items())
    for f in (Path(__file__).resolve(),Path(__file__).with_name('ablation_inputs_v1.py'),Path(__file__).with_name('length_policy_v1.py'),Path(__file__).with_name('length_client_v1.py'),Path(__file__).with_name('length_transport_v1.py'),Path(__file__).with_name('method_v11.py'),Path(__file__).with_name('method_v10.py'),Path(__file__).with_name('color_diagnostics_v11.py'),Path(__file__).with_name('capture_borders_v11.cjs'),Path(__file__).with_name('compositor_v11.py'),Path(__file__).with_name('method_v9.py'),Path(__file__).with_name('method_v6.py'),Path(__file__).with_name('method.py'),Path(__file__).with_name('compiler_v6.py'),Path(__file__).with_name('dom_diagnostics_v7.py'),Path(__file__).with_name('capture_text_v7.cjs'),
              ROOT/'research/paper_pipeline_html_v1/generation_validate_v4.py',
              ROOT/'research/paper_pipeline_html_v1/generation_v2.py',inputs/'COHORT.json'):
        bindings[str(f)]=sha(f)
    cases=read(inputs/'generation-evidence/SOURCES.json')
    output.mkdir(exist_ok=False)
    save(output/'PROTOCOL.json',dict(status='authorized_prepared',authorization_reference='2026-11-10 user explicitly requested all needed controls and ablations on original20, including symmetric automatic length-budget escalation.',
        pages=list(cases),models=MODELS,sources=str(inputs/'generation-evidence/SOURCES.json'),cohort=str(inputs/'COHORT.json'),
        input_bindings=bindings,release_manifest=prior['release_manifest'],release_sha256=prior['release_sha256'],
        wire_max_tokens={m:32768 if m.startswith('deepseek') else 16384 for m in MODELS},
        length_ladders=LADDERS,group_logical_cap=2,page_logical_cap={p:2*len(c['entry']['preflight']['groups']) for p,c in cases.items()},
        intervention=read(inputs/'COHORT.json'),factor_definitions={'G':'explicit functional ownership/shallow decomposition vs one whole-page frame; detail images are the separate C factor','C':'local detail images present or absent','D':'executable local DSL vs group HTML with same prepared evidence','F':'initial accepted output vs at most one model visual correction; structural repair consumes that slot'},method='Shared compositor preserves the proven closed canvas underlay when source surround strips have at least256 support pixels, including thin strips below the former2% cutoff. Group uniform fill may be removed; geometry and children are unchanged. Generation instruction adds a single inner content container independent of the shallow root direction, source-edge gap accounting and adequate natural text line boxes. No host tree/style rewriting. One source-owned group per request. Host supplies group identity. Same source evidence, initial call and optional correction slot per group for Direct and hierarchical DSL. Strict original structure plus additive text/input fontStyle, letterSpacing and sans-serif family. Factored identical style schemas and field-level error feedback. HTML maps sans-serif natively; compiler_v6.py maps the same logical family to platform fonts in RN. Canonical hierarchy is operational. The decoder may remove only empty children/nodes aliases outside the authoritative flat node list, with a receipt; nonempty descendants, annotations, styles, text and actions are never dropped. Full canonical validation still applies. No output styles are rewritten by the transport.',
        generation_validation='Exact source-perimeter/CSS-border correspondence, high-confidence source fill boundaries and uniform background points are measured identically on both arms, with explicit fractional-coordinate correction guidance. No generated styles or geometry are rewritten by these diagnostics. One shared correction slot: structural errors first; if unused, fixed source-geometry diagnostics and exact source-line DOM wrap detection with current preview. The same DOM algorithm is applied to Direct and DSL. Structurally invalid visual corrections retain accepted first output. No SSIM/LPIPS candidate selection.',
        arms=dict(raw='first structurally accepted DSL before preview feedback',generated='DSL after optional model correction, before final feedback',full='generated plus fixed shared feedback',direct_initial='first structurally accepted HTML',direct_groups='HTML after the same optional model correction'),
        cohort_use='All original20 are reused development pages. No heldout claim. All ablation outcomes retained; technical pilot gate only, not quality selection.',
        budget_change='Per-group batching increases page call ceilings versus the earlier max3-group batches. Both arms have the identical new schedule; comparisons against old runs are not isolated equal-budget causal effects.'))


def run(output,node,pages,models,initial_dsl_only=False):
    enable_typography();enable_compositor()
    path=output/'PROTOCOL.json';protocol=read(path);digest=sha(path)
    assert set(pages)<=set(protocol['pages']) and set(models)<=set(protocol['models'])
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    verify_release(protocol['release_manifest'],protocol['release_sha256'])
    cases=read(protocol['sources']);slots={m:BoundedSemaphore(3) for m in models};stopped={m:Event() for m in models};proxy=system_proxy();emit=base.HtmlEmitter(node)

    def client_for(folder,model,lock):
        return Client(folder,model,path,proxy)

    def saved_call(client,folder,tag,body,bindings):
        with slots[body['model']]:
            if stopped[body['model']].is_set():raise StopRun('MODEL_PROVIDER_STOP')
            text,_=client.call(tag,body,bindings)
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
            except Exception as error:
                result=dict(status='failed',reason=type(error).__name__+':'+str(error))
                if isinstance(error,StopRun):stopped[model].set()
            finally:
                result['physical_calls']=sum(e['event']=='started' for e in client.events())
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
        if first['status']=='accepted' and first['attempt']==1 and capture['status']=='rendered':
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
                    except Exception as error:
                        result['correction_error']=type(error).__name__+':'+str(error)
                        if isinstance(error,StopRun):stopped[model].set()
                    finally:
                        result['physical_calls']=sum(e['event']=='started' for e in client.events());client.close()
        # Physical attempts include separately logged length tiers and transient retries.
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
    save(output/'PROVIDER_STATUS.json',dict(stopped_models=[m for m in models if stopped[m].is_set()]))
    print({m:{k:v for k,v in s.items() if k!='cells'} for m,s in summary.items()},flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);p.add_argument('node');p.add_argument('--prepare-inputs',type=Path);p.add_argument('--pages',nargs='+');p.add_argument('--models',nargs='+',default=MODELS)
    p.add_argument('--initial-dsl-only',action='store_true')
    a=p.parse_args();output=a.output.resolve()
    if a.prepare_inputs:prepare(a.prepare_inputs.resolve(),output)
    if a.pages:run(output,a.node,a.pages,a.models,a.initial_dsl_only)
