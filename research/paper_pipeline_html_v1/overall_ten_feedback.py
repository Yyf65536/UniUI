"""Common deterministic feedback and whole-page paired reporting for overall-ten."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import time

import numpy as np
from PIL import Image

from paper_canvas_surface_v1 import html_underlay, reveal, surface, surround_color
from paper_pipeline_v1.pipeline import adapt
from paper_repeat_frames_v1 import repair as repair_frames
from paper_source_column_fit_v1 import repair as fit_columns
from paper_split_heading_v1 import repair as split_heading
from paper_surface_rows_v1 import repair as repair_surfaces
from uniui.fullpage_metrics import load_srgb
from viewport_v4.common import ROOT, read, save, sha
from viewport_v8.feedback_v6 import replay

from .compiler import compile_html, css
from .feedback import HtmlEmitter
from .landmarks import lower_landmarks
from .overall_ten import SOURCE, score
from .source_positions import repair as repair_positions
from .web_feedback import gate_inventory


def capture(folder):
    return read(folder/'render/GeneratedScreen.json')['diagnostics']


def propose_step(name, folder, entry, image, emitter, destination):
    shallow=read(folder/'shallow.json')
    local=read(folder/'local.json')
    diagnostics=capture(folder)
    if name=='source_adaptation':
        new_shallow, revised, proof=adapt(shallow,local,entry)
        changed=(new_shallow,revised)!=(shallow,local)
    else:
        new_shallow=shallow
        function={'split_heading':split_heading,'column_fit':fit_columns,'source_positions':repair_positions,
                  'frame_tracks':repair_frames,'surface_rows':repair_surfaces}[name]
        if name in ('frame_tracks','surface_rows'):
            revised,proof=function(local,entry,image,diagnostics)
        else:
            revised,proof=function(local,entry,diagnostics)
        changed=local!=revised
    result=dict(step=name,changed=changed,accepted=False,proof=proof)
    if not changed:
        return folder,result
    candidate=emitter(destination,new_shallow,revised,entry)
    new_issues=gate_inventory(candidate)-gate_inventory(folder)
    result.update(candidate=str(candidate),accepted=not new_issues,new_issues=[list(x) for x in new_issues])
    return (candidate if result['accepted'] else folder),result


def full_one(root, raw, entry, node):
    root.mkdir(parents=True,exist_ok=False)
    emitter=HtmlEmitter(node)
    image,_=load_srgb(Path(entry['receipt']['reference']),assume_untagged_srgb=True)
    folder=raw
    history=[]
    for name in ('source_adaptation','split_heading','column_fit','source_positions','frame_tracks','surface_rows'):
        if name=='split_heading':
            revised,_=replay(folder,root/'mobile-feedback',entry,emit=emitter)
            new_issues=gate_inventory(revised)-gate_inventory(folder)
            history.append(dict(step='mobile_feedback_v6',changed=revised!=folder,
                                accepted=not new_issues,new_issues=[list(x) for x in new_issues]))
            if not new_issues:
                folder=revised
        try:
            folder,report=propose_step(name,folder,entry,image,emitter,root/name)
        except (AssertionError,ValueError,KeyError,subprocess.SubprocessError) as e:
            report=dict(step=name,changed=True,accepted=False,error=str(e))
        history.append(report)
    shallow=read(folder/'shallow.json')
    local=read(folder/'local.json')
    groups=entry['preflight']['groups']
    record=surface(image,groups)
    surround=surround_color(image)
    paint=[]
    if record and surround and 'gradient' not in shallow['background']:
        shallow=deepcopy(shallow)
        shallow['background']['color']=surround
        local,paint=reveal(local,groups,image,record,surround)
    code,proof,dsl=compile_html(shallow,local,entry['preflight'])
    if record:
        code=html_underlay(code,record,css)
    html,tags=lower_landmarks(code,dsl)
    final=root/'final';final.mkdir()
    file=final/'index.html'
    file.write_text(html,encoding='utf-8')
    for name,value in [('shallow',shallow),('local',local),('unified-dsl',dsl),('compile-proof',proof)]:
        save(final/f'{name}.json',value)
    subprocess.run([node,str(ROOT/'renderers/html-layout-render.js'),str(file),
                    str(final/'render'),*map(str,dsl['canvas'])],check=True,timeout=90)
    if capture(final)!=capture(folder):
        raise ValueError('PAINT_OR_LANDMARK_LAYOUT_DRIFT')
    save(final/'STRONG_GATE.json',read(folder/'STRONG_GATE.json'))
    return dict(status='rendered',folder=str(final),ssim=score(final,entry),
                geometry_issues=gate_inventory(folder).total(),history=history,
                paint=paint,source_canvas_underlay=record,landmarks=tags,
                raw_local_sha256=sha(raw/'local.json'))


def build_full(output,node):
    protocol=read(output/'PROTOCOL.json')
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    sources=read(SOURCE/'SOURCES.json')
    pending={(m,p) for m in protocol['models'] for p in protocol['pages']}
    def execute(model,page,data):
        root=output/model/'full'/f'page-{page}'
        if (root/'RESULT.json').exists():
            return
        if data['status']!='rendered':
            root.mkdir(parents=True,exist_ok=True)
            result=dict(status='blocked_by_dsl',reason=data['status'])
        else:
            try:
                result=full_one(root,Path(data['folder']),sources[page]['entry'],node)
            except (AssertionError,ValueError,KeyError,subprocess.SubprocessError) as error:
                result=dict(status='invalid_or_render_failed',reason=str(error))
        save(root/'RESULT.json',result)
        print(model,page,'full',result['status'],result.get('reason',''),flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures=[]
        while pending:
            for model,page in sorted(pending):
                f=output/model/'raw'/f'page-{page}'/'RESULT.json'
                if not f.exists():
                    continue
                try:
                    data=read(f)
                except json.JSONDecodeError:
                    continue
                futures.append(pool.submit(execute,model,page,data))
                pending.remove((model,page))
            if pending:
                time.sleep(5)
        for task in as_completed(futures):
            task.result()


def request_counts(path):
    if not path.exists():
        return {}
    records=[json.loads(l) for l in path.read_text().splitlines()]
    stats=dict(physical=sum(r['event']=='started' for r in records),
               seconds=sum(r.get('wall_seconds',0) for r in records), input_tokens=0, output_tokens=0)
    for record in records:
        usage=record.get('usage') or {}
        stats['input_tokens']+=usage.get('input_tokens',usage.get('prompt_tokens',0)) or 0
        stats['output_tokens']+=usage.get('output_tokens',usage.get('completion_tokens',0)) or 0
    return stats


def paired(rows,left,right):
    pairs=[(v[left]['ssim'],v[right]['ssim']) for v in rows if
           v[left]['status']==v[right]['status']=='rendered']
    if not pairs:
        return dict(n=0)
    array=np.asarray(pairs)
    delta=array[:,0]-array[:,1]
    rng=np.random.default_rng(20261109)
    values=rng.choice(delta,size=(10000,len(delta)),replace=True).mean(axis=1)
    return dict(n=len(pairs),means=list(array.mean(axis=0)),mean_delta=float(delta.mean()),
                paired_bootstrap_95=list(np.quantile(values,[.025,.975])),
                wins=int((delta>1e-7).sum()),ties=int((abs(delta)<=1e-7).sum()),losses=int((delta< -1e-7).sum()))


def report(output):
    from evaluate_html import DEFAULT_IGNORED_STRUCT_TAGS, evaluate_pair
    p=read(output/'PROTOCOL.json')
    rows={}
    models={}
    arms=('direct_evidence','raw','full')
    for model in p['models']:
        by_page=[]
        for page in p['pages']:
            row={'page':page}
            for arm in arms:
                root=output/model/arm/f'page-{page}'
                status_file=root/'RESULT.json'
                value=read(status_file) if status_file.exists() else dict(status='not_run')
                if value['status']=='rendered':
                    reference=ROOT.parent/'web_datasets/d2c'/f'{page}.html'
                    html=Path(value['folder'])/'index.html'
                    value['structure']=evaluate_pair(reference,html,DEFAULT_IGNORED_STRUCT_TAGS)
                value['usage']=request_counts(root/'requests.jsonl')
                row[arm]=value
            by_page.append(row)
        rows[model]=by_page
        models[model]=dict(
           rendered={arm:sum(v[arm]['status']=='rendered' for v in by_page) for arm in arms},
           full_vs_direct=paired(by_page,'full','direct_evidence'),
           full_vs_raw=paired(by_page,'full','raw'),
           raw_vs_direct=paired(by_page,'raw','direct_evidence'),
           usage={arm:{k:sum(v[arm]['usage'].get(k,0) for v in by_page)
                       for k in ('physical','input_tokens','output_tokens','seconds')} for arm in arms},
           geometry_issues={arm:sum(v[arm].get('geometry_issues',0) for v in by_page) for arm in ('raw','full')})
    result=dict(pages=p['pages'],models=models,cells=rows,shared_shallow_usage='7 new shared stages and 3 frozen reused. Not charged separately to either model in per-arm ledger.',
                interpretation='Paired whole-page development metrics. Direct receives matching source evidence and one generation. Full and raw reuse the same DSL. Different inference budgets; no equal-budget or generalization claim.')
    save(output/'SUMMARY.json',result)
    print(json.dumps(models,ensure_ascii=False,indent=2),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('node')
    parser.add_argument('--report-only',action='store_true')
    args=parser.parse_args()
    output=args.output.resolve()
    if not args.report_only:
        build_full(output,args.node)
    report(output)


if __name__=='__main__':
    main()
