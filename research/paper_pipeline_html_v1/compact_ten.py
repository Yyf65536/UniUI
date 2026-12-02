"""Fixed ten-page regional test of the local prompt, using Mobile stage contracts."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
import fcntl
import json
import math
from pathlib import Path
import subprocess
from threading import BoundedSemaphore

from PIL import Image

from paper_compact_tracks_v1 import compact
from paper_source_rectangles_v1 import for_group, observe
from paper_pipeline_v1.clients import LegacyClient, OfficialClient, ScopedClient, verify_release
from paper_pipeline_v1.policy import OFFICIAL, model_policy
from paper_pipeline_v1.stage import stage
from uniui.fullpage_metrics import fullframe_ssim, load_srgb
from viewport_v2.dsl import groups_native
from viewport_v3_live.client import StopRun, TerminalBatch
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.gates import gate
from viewport_v4.topology import adapt
from viewport_v8 import source_advance_evidence_v3 as advances
from viewport_v8.probe import system_proxy

from .compact_multimodel import MODELS, ARMS
from .compiler import compile_html
from .deepseek_snapshot_pair import PinnedLegacy
from .source_prompt_pilot import GUIDANCE, INPUT

TARGETS = {'69':'g03','87':'g03','360':'g03','395':'g03','689':'g04',
           '1215':'g05','1492':'g04','1915':'g02','1963':'g04','2818':'g03'}
EXISTING = {'69','360','1492'}
LUNA = MODELS[0]


def pixel_box(box):
    return [math.floor(box[0]), math.floor(box[1]), math.ceil(box[2]), math.ceil(box[3])]


def evidence_table(image, records, group):
    current = compact(image, {group['id']: records})[group['id']]
    others = current.pop('other_rectangles')
    current['surface_columns'] = ['left','top','right','bottom','fill','flat_color_fraction']
    current['surfaces'] = [[*item['box'],item['color'],item['flat_color_fraction']] for item in others]
    return current


def prepare(output, node):
    original = read(INPUT/'PROTOCOL.json')
    verify_release(original['release_manifest'], original['release_sha256'])
    old = read(INPUT/'SOURCES.json')
    data = ROOT.parent/'web_datasets'
    inputs,bindings = {},{}
    for page,gid in TARGETS.items():
        folder = output/'inputs'/page
        folder.mkdir(parents=True,exist_ok=False)
        source = (data/'d2c'/f'{page}.png').resolve()
        grouping = data/'group'/f'{page}.json'
        if source.with_suffix('.json').exists():
            raise ValueError('SOURCE_FROM_ANNOTATED_BATCH:'+page)
        if page in EXISTING:
            entry=old[page]['entry']
            evidence=Path(old[page]['evidence'])
            initial=INPUT/LUNA/f'page-{page}'/'shallow.json'
        else:
            vision=output/'ocr'/f'vision-{page}.json'
            obs=read(vision)
            assert obs['source_sha256']==sha(source)
            canvas=obs['source_size']
            pre=adapt(dict(groups=groups_native(read(grouping),canvas,canvas), canvas=canvas,
                           native_size=canvas, valid=True),{})
            ocr=folder/'ocr.json'
            rows=[]
            for item in obs['observations']:
                x,y,w,h=item['box']
                if w>0 and h>0:
                    rows.append(dict(id=len(rows)+1,content=item['text'],column_min=max(0,x),row_min=max(0,y),
                                     column_max=min(canvas[0],x+w),row_max=min(canvas[1],y+h)))
            save(ocr,{'texts':rows})
            receipt=dict(page=page,reference=str(source),reference_sha256=sha(source),canvas=canvas,
                         native_size=canvas,transform={'scale_xy':[1,1]},policy='web_full_source_at_native_pixels')
            entry=dict(receipt=receipt,preflight=pre,review=dict(ocr_path=str(ocr),ocr_sha256=sha(ocr),source_only=True))
            initial=None
            tasks,measured=folder/'tasks.json',folder/'measured.json'
            save(tasks,advances.inputs(entry))
            subprocess.run([node,str(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'),
                            str(tasks),str(measured)],check=True,timeout=90)
            raw=read(measured)
            evidence=folder/'source-advances.json'
            save(evidence,advances.assemble(entry,raw['rows'],raw['browser_version']))
            bindings[str(vision)]=sha(vision)
        groups=entry['preflight']['groups']
        advances.validated_chunk(entry,groups,read(evidence))
        selected=next(g for g in groups if g['id']==gid)
        crop=folder/'crop.png'
        with Image.open(source) as image:
            records=for_group(observe(image),selected)
            if not records:
                raise ValueError('EMPTY_RECTANGLE_EVIDENCE:'+page)
            table=evidence_table(image,records,selected)
            image.crop(pixel_box(selected['box'])).save(crop)
        table_path=folder/'tracks.json'
        save(table_path,table)
        for path in (source,grouping,evidence,Path(entry['review']['ocr_path']),crop,table_path,initial):
            if path:
                bindings[str(path)]=sha(path)
        inputs[page]=dict(entry=entry,source_advances=str(evidence),group=gid,crop=str(crop),tracks=str(table_path),
                          shallow=str(initial) if initial else None,region_px=pixel_box(selected['box']))
        print('prepared',page,selected['name'],len(records),flush=True)
    input_path=output/'SOURCES.json'
    save(input_path,inputs)
    for f in (input_path,Path(__file__).resolve(),Path(__file__).with_name('source_prompt_pilot.py'),
              Path(__file__).with_name('compiler.py'),Path(__file__).with_name('deepseek_snapshot_pair.py'),
              ROOT/'research/paper_compact_tracks_v1.py',ROOT/'research/paper_source_rectangles_v1.py',
              ROOT/'renderers/html-layout-render.js'):
        bindings[str(f)]=sha(f)
    save(output/'PROTOCOL.json',dict(status='authorized_prepared',authorization_reference='User asked to expand fixed short-table test to ten screenshots.',
      pages=list(TARGETS),models=MODELS,arms=ARMS,targets=TARGETS,paired_unit='one source-selected region per screenshot',
      first_logical_calls_max=80,shared_shallow_first_calls_max=7,structural_corrections_per_stage=1,
      per_cell_physical_cap=3,deepseek_reported_snapshot='deepseek-v4.1-flash-1017',
      input_bindings=bindings,release_manifest=original['release_manifest'],release_sha256=original['release_sha256'],
      scope='Development test. No full-page claims. Primary metric is paired region SSIM with failures kept.'))


class MeasuredClient:
    def __init__(self,client,semaphore,table=None):
        self.client,self.semaphore,self.table=client,semaphore,table

    def call(self,tag,body,images):
        if self.table is not None:
            body['input'][0]['content'].append(dict(type='input_text',text=GUIDANCE+json.dumps(
                 self.table,ensure_ascii=False,separators=(',',':'))+
                 '\nCoordinates in the table are absolute viewport pixels. The crop starts at its ownership-box origin. '
                 'Use repeated tracks only when present. This table is input evidence, never a response field.'))
        with self.semaphore:
            return self.client.call(tag,body,images)


def selected_entry(entry,gid):
    result=deepcopy(entry)
    pre=result['preflight']
    group=next(g for g in pre['groups'] if g['id']==gid)
    pre['groups']=[group]
    pre['topology']={'flow':dict(kind='group',id=gid,box=group['box'],core_box=group['core_box']),'layers':[]}
    return result


class RegionalEmitter:
    def __init__(self,node):
        self.node=node

    def __call__(self,folder,shallow,local,entry):
        code,proof,dsl=compile_html(shallow,local,entry['preflight'])
        marker='<main style="'
        assert code.count(marker)==1
        code=code.replace(marker,marker+'display:flow-root;',1)
        folder.mkdir(parents=True,exist_ok=False)
        (folder/'index.html').write_text(code,encoding='utf-8')
        for name,value in [('shallow',shallow),('local',local),('unified-dsl',dsl),('compile-proof',proof)]:
            save(folder/f'{name}.json',value)
        subprocess.run([self.node,str(ROOT/'renderers/html-layout-render.js'),str(folder/'index.html'),
                        str(folder/'render'),*map(str,dsl['canvas'])],check=True,timeout=90)
        rendered=read(folder/'render/GeneratedScreen.json')
        measured={r['id']:r['box'] for r in rendered['diagnostics']['dslGeometry']}
        assert set(measured)=={n['id'] for n in proof['nodes']}|{c['id'] for c in dsl['components']}
        for component in dsl['components']:
            assert max(abs(a-b) for a,b in zip(measured[component['id']],component['box']))<=1/32
        save(folder/'STRONG_GATE.json',gate(dsl,rendered))
        return folder


def score(folder,item):
    reference,_=load_srgb(Path(item['entry']['receipt']['reference']),assume_untagged_srgb=True)
    rendered,_=load_srgb(folder/'render/GeneratedScreen.png',assume_untagged_srgb=True)
    crop=item['region_px']
    return dict(region_ssim=fullframe_ssim(reference.crop(crop),rendered.crop(crop))['ssim_gray_fullframe_v1'],
                region=crop,geometry_issues=len(read(folder/'STRONG_GATE.json')['issues']),
                folder=str(folder))


def run(output,node):
    manifest=output/'PROTOCOL.json'
    p=read(manifest)
    assert p['targets']==TARGETS and p['status']=='authorized_prepared'
    assert all(sha(f)==digest for f,digest in p['input_bindings'].items())
    verify_release(p['release_manifest'],p['release_sha256'])
    sources=read(output/'SOURCES.json')
    proxy=system_proxy()
    limits={m:BoundedSemaphore(3 if m in ('glm-5.3-flash','deepseek-v4.1-flash') else 4) for m in MODELS}
    emit=RegionalEmitter(node)
    def evaluate(model,page,arm,initial=None):
        if (output/'CANCEL_NEW_REQUESTS.json').exists():
            return None
        item=sources[page];entry=item['entry'];groups=entry['preflight']['groups']
        is_shallow=arm=='shared_shallow'
        if is_shallow and item['shallow']:
            return read(item['shallow'])
        if is_shallow:
            root=output/'shared-shallow'/f'page-{page}'
        else:
            root=output/model/arm/f'page-{page}'
        root.mkdir(parents=True,exist_ok=False)
        route=model_policy(model)[0]
        cap=p['per_cell_physical_cap']
        with (root/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            raw=(OfficialClient(root,model,cap,proxy) if route==OFFICIAL else
                 PinnedLegacy(root) if model.startswith('deepseek') else LegacyClient(root,model,cap))
            if initial is None and not is_shallow:
                raise ValueError('MISSING_SHARED_SHALLOW')
            # The accepted shared shallow is frozen as another hashed input before each local arm.
            scope=p;path=manifest
            if not is_shallow:
                shared=Path(initial)
                scope=deepcopy(p)
                scope['input_bindings'][str(shared)]=sha(shared)
                path=root/'CELL_PROTOCOL.json'
                save(path,scope)
            client=ScopedClient(raw,lock,path,sha(path),scope,model,'full')
            try:
                table=({item['group']:read(item['tracks'])} if arm=='compact_tracks' else None)
                measured=MeasuredClient(client,limits[model],table)
                img=[('source viewport',Path(entry['receipt']['reference']))]
                evidence=read(item['source_advances'])
                if is_shallow:
                    value,meta=stage(measured,root,page,'shallow',1,entry,groups,img,
                                     model=model,source_advances=evidence)
                    save(root/'SHALLOW.json',value)
                    result=dict(status='accepted',attempt=meta['attempt'])
                    return value
                gid=item['group']
                group=next(g for g in groups if g['id']==gid)
                shallow=read(initial)
                subset=dict(shallow,groups=[g for g in shallow['groups'] if g['id']==gid])
                img.append((gid+' canonical crop',Path(item['crop'])))
                local,meta=stage(measured,root,page,'local',1,entry,[group],img,subset,
                                 model=model,source_advances=evidence)
                folder=emit(root/'rendered',subset,local,selected_entry(entry,gid))
                result=dict(status='rendered',attempt=meta['attempt'],**score(folder,item))
                return result
            except (StopRun,TerminalBatch) as exc:
                result=dict(status='failed',reason=str(exc))
                return None if is_shallow else result
            except (AssertionError,ValueError,KeyError,subprocess.SubprocessError) as exc:
                result=dict(status='local_error',reason=str(exc))
                return None if is_shallow else result
            finally:
                if 'result' in locals():
                    save(root/'RESULT.json',result)
                    print(model,page,arm,result['status'],result.get('reason',''),flush=True)
                client.close()

    tasks={}
    with ThreadPoolExecutor(max_workers=18) as pool:
        shallow={pool.submit(evaluate,LUNA,page,'shared_shallow'):page for page in TARGETS}
        for future in as_completed(shallow):
            page=shallow[future]
            if future.result() is None:
                continue
            path=sources[page]['shallow'] or str(output/'shared-shallow'/f'page-{page}'/'SHALLOW.json')
            for model in MODELS:
                for arm in ARMS:
                    task=pool.submit(evaluate,model,page,arm,path)
                    tasks[task]=(model,page,arm)
        for task in as_completed(tasks):
            task.result()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('node')
    parser.add_argument('--prepare-only',action='store_true')
    args=parser.parse_args()
    path=args.output.resolve()
    if not (path/'PROTOCOL.json').exists():
        prepare(path,args.node)
    if not args.prepare_only:
        run(path,args.node)


if __name__=='__main__':
    main()
