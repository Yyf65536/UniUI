"""Apply a fixed acceptance guard to already-paid model proposals, both arms."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
import subprocess
from viewport_v4.common import ROOT,read,save,sha
from paper_pipeline_v1.clients import verify_release
from paper_pipeline_html_v1 import generation_v2 as base
from uniui.fullpage_metrics import load_srgb
from .method_v6 import enable_typography
from .proposal_guard_v8 import features,decide


def prepare(previous,output):
    parent=read(previous/'PROTOCOL.json');assert all(sha(f)==h for f,h in parent['input_bindings'].items())
    protocol=deepcopy(parent);protocol.update(producer=str(previous),producer_protocol_sha256=sha(previous/'PROTOCOL.json'),new_paid_calls=0,
        method=parent['method']+' Fixed source-constraint acceptance of model proposals, on both arms. A rejected group keeps its first accepted payload byte-for-byte at the canonical boundary; no style patch, metric selection or additional model call.',
        guard_policy='No newly lost supported source line/surface, no new single-line wrapping, and no source anchor/width/surface-boundary deterioration exceeding8px. Identity proposals always pass. The policy is frozen before extension10 generation.',
        generation_validation='Producer proposals use the same paired correction slots. The group acceptance guard is evaluated before the fixed final feedback. First, proposal and chosen payloads remain auditable.')
    for file in (previous/'PROTOCOL.json',Path(__file__).resolve(),Path(__file__).with_name('proposal_guard_v8.py'),Path(__file__).with_name('capture_text_v7.cjs'),Path(__file__).with_name('method_v6.py'),Path(__file__).with_name('compiler_v6.py')):
        protocol['input_bindings'][str(file)]=sha(file)
    output.mkdir(exist_ok=False);save(output/'PROTOCOL.json',protocol)


def run(output,node,pages,models):
    enable_typography();protocol=read(output/'PROTOCOL.json');producer=Path(protocol['producer'])
    assert set(pages)<=set(protocol['pages']) and set(models)<=set(protocol['models'])
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items());verify_release(protocol['release_manifest'],protocol['release_sha256'])
    cases=read(protocol['sources']);emit=base.HtmlEmitter(node)

    def one(model,page,arm):
        case=cases[page];entry=case['entry'];groups=entry['preflight']['groups'];first_arm='raw' if arm=='dsl' else 'direct_initial';final_arm='generated' if arm=='dsl' else 'direct_groups'
        original=producer/model/first_arm/f'page-{page}'/'RESULT.json';proposal=producer/model/final_arm/f'page-{page}'/'RESULT.json'
        before=read(original);after=read(proposal);folder=output/model/final_arm/f'page-{page}';folder.mkdir(parents=True,exist_ok=True)
        first_dest=output/model/first_arm/f'page-{page}';first_dest.mkdir(parents=True,exist_ok=True)
        if not (first_dest/'RESULT.json').exists():save(first_dest/'RESULT.json',dict(before,producer_result=str(original),producer_result_sha256=sha(original)))
        if (folder/'RESULT.json').exists():return read(folder/'RESULT.json')
        files=[original,proposal]
        for g in groups:files.extend(producer/model/'groups'/page/arm/g['id']/f for f in ('FIRST.json','FINAL.json'))
        bindings={str(f):sha(f) for f in files}
        if (folder/'INPUT_BINDINGS.json').exists():assert read(folder/'INPUT_BINDINGS.json')==bindings
        else:save(folder/'INPUT_BINDINGS.json',bindings)
        if before['status']!='rendered':
            result=dict(before,producer_result=str(original),guard_not_available='No first accepted page');save(folder/'RESULT.json',result);return result
        first=[read(producer/model/'groups'/page/arm/g['id']/'FIRST.json') for g in groups]
        proposed=[read(producer/model/'groups'/page/arm/g['id']/'FINAL.json') for g in groups]
        changed=[a['canonical']!=b.get('canonical') for a,b in zip(first,proposed)]
        decisions={};chosen=[]
        if any(changed) and after['status']=='rendered':
            before_features=features(case,Path(before['folder']),folder/'first-features',node)
            after_features=features(case,Path(after['folder']),folder/'proposal-features',node)
        for group,a,b,different in zip(groups,first,proposed,changed):
            gid=group['id']
            if not different:decision=dict(accept=True,reasons=[],identity_payload=True)
            elif after['status']!='rendered':decision=dict(accept=False,reasons=[dict(kind='proposal_render_failure')])
            else:decision=decide(before_features['groups'][gid],after_features['groups'][gid])
            decision.update(changed=different,chosen='proposal' if decision['accept'] else 'first',
                first_payload_sha256=sha(producer/model/'groups'/page/arm/gid/'FIRST.json'),proposal_payload_sha256=sha(producer/model/'groups'/page/arm/gid/'FINAL.json'))
            decisions[gid]=decision;chosen.append(b if decision['accept'] else a)
        save(folder/'GENERATION_ACCEPTANCE.json',dict(groups=decisions,quality_score_used=False,payload_rewritten=False,new_paid_calls=0))
        rejected=[g for g,d in decisions.items() if not d['accept']]
        if not rejected:result=dict(after,reused_producer_result=str(proposal),guard_rejected_groups=[])
        else:
            image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True);backdrop=base.surface(image,groups)
            paint=dict(closed=backdrop,planes=[] if backdrop else base.planes(image,groups),surround=base.surround_color(image) if backdrop else None)
            shallow=read(case['shallow'])
            if arm=='dsl':
                local=dict(locals=[item for value in chosen for item in value['canonical']['locals']])
                initial=emit(folder/'rendered',shallow,local,entry)
                result=base.dsl_emit(folder,initial,entry,paint,image,node,False);result['initial_folder']=str(initial)
            else:
                payload={gid:item for value in chosen for gid,item in value['canonical'].items()}
                html,changes=base.direct_compose(shallow,payload,entry,paint,image)
                result=dict(status='rendered',folder=str(folder),ssim=base.render(folder,html,entry,node),paint=changes)
            result['guard_rejected_groups']=rejected
        assert all(sha(f)==h for f,h in bindings.items())
        save(folder/'RESULT.json',result);print(model,page,final_arm,result['status'],result.get('ssim'),'guard rejected',rejected,flush=True)
        return result

    with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(lambda t:one(*t),[(m,p,a) for p in pages for m in models for a in ('dsl','html')]))
    def full(model,page):
        case=cases[page];entry=case['entry'];folder=output/model/'full'/f'page-{page}';folder.mkdir(parents=True,exist_ok=True)
        if (folder/'RESULT.json').exists():return
        accepted=read(output/model/'generated'/f'page-{page}'/'RESULT.json');previous=producer/model/'full'/f'page-{page}'/'RESULT.json'
        if not accepted.get('guard_rejected_groups'):
            result=dict(read(previous),reused_producer_result=str(previous),producer_result_sha256=sha(previous))
        elif accepted['status']!='rendered':result=dict(status='blocked',reason='generation_failed')
        else:
            image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True);groups=entry['preflight']['groups'];backdrop=base.surface(image,groups)
            paint=dict(closed=backdrop,planes=[] if backdrop else base.planes(image,groups),surround=base.surround_color(image) if backdrop else None)
            shared=base.full_one(folder/'mobile-feedback',Path(accepted['initial_folder']),entry,node)
            final,history=base.feedback(Path(shared['folder']),folder/'source-feedback',entry,image,emit)
            result=base.dsl_emit(folder,final,entry,paint,image,node,True);result.update(history=history,shared_feedback=shared['history'])
        save(folder/'RESULT.json',result);print(model,page,'full',result['status'],result.get('ssim'),flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(lambda t:full(*t),[(m,p) for p in pages for m in models]))
    summary={}
    for model in protocol['models']:
        rows=[]
        for page in protocol['pages']:
            row=dict(page=page)
            for arm in ('raw','generated','full','direct_initial','direct_groups'):
                file=output/model/arm/f'page-{page}'/'RESULT.json';row[arm]=read(file) if file.exists() else dict(status='not_run')
            rows.append(row)
        summary[model]=dict(cells=rows,full_vs_direct=base.paired(rows,'full','direct_groups'),generated_vs_direct=base.paired(rows,'generated','direct_groups'),raw_vs_direct_initial=base.paired(rows,'raw','direct_initial'))
    save(output/'SUMMARY.json',summary)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);p.add_argument('node');p.add_argument('--prepare-from',type=Path);p.add_argument('--pages',nargs='+');p.add_argument('--models',nargs='+',default=['gpt-5.6-luna','glm-5.3-flash','deepseek-v4.1-flash'])
    a=p.parse_args();output=a.output.resolve()
    if a.prepare_from:prepare(a.prepare_from.resolve(),output)
    if a.pages:run(output,a.node,a.pages,a.models)
