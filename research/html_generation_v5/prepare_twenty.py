"""Frozen twenty-source preparation; no reference HTML is consumed."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import fcntl
from pathlib import Path
import subprocess

from PIL import Image
from paper_pipeline_v1.clients import OfficialClient, ScopedClient, verify_release
from paper_pipeline_v1.stage import stage
from viewport_v2.dsl import groups_native
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.topology import adapt
from viewport_v8 import source_advance_evidence_v3 as advances
from viewport_v8.probe import system_proxy
from paper_pipeline_html_v1 import generation_evidence as evidence


def prepare(root, node):
    cohort = read(root/'COHORT.json')
    old_root = ROOT/'outputs/html-generation-v2-evidence-20261109'
    old = read(old_root/'SOURCES.json')
    prior = read(ROOT/'outputs/html-generation-v2-matched10-20261109/PROTOCOL.json')
    verify_release(prior['release_manifest'], prior['release_sha256'])
    binary = root/'source-ocr'
    subprocess.run(['swiftc', str(ROOT/'research/source_vision_ocr.swift'), '-o', str(binary)], check=True)
    inputs, plans, bindings = {}, {}, {str(root/'COHORT.json'):sha(root/'COHORT.json'), str(binary):sha(binary), str(Path(__file__).resolve()):sha(__file__)}
    for page in cohort['original10']:
        case = old[page]
        inputs[page] = dict(entry=case['entry'], source_advances=case['source_advances'])
        plans[page] = dict(shallow=case['shallow'])
        bindings[str(Path(case['shallow']))] = sha(case['shallow'])
    for selected in cohort['selected']:
        page = selected['page']; folder = root/'source'/page; folder.mkdir(parents=True)
        source = Path(selected['source']); grouping = Path(selected['grouping'])
        assert sha(source)==selected['source_sha256'] and sha(grouping)==selected['grouping_sha256']
        vision = folder/'vision.json'
        subprocess.run([str(binary),str(source),str(vision)],check=True,timeout=120)
        observed = read(vision); canvas=observed['source_size']
        pre = adapt(dict(groups=groups_native(read(grouping),canvas,canvas),canvas=canvas,native_size=canvas,valid=True),{})
        texts=[]
        for row in observed['observations']:
            x,y,w,h = row['box']
            if w>0 and h>0:
                texts.append(dict(id=len(texts)+1,content=row['text'],column_min=max(0,x),row_min=max(0,y),column_max=min(canvas[0],x+w),row_max=min(canvas[1],y+h)))
        ocr=folder/'ocr.json';save(ocr,dict(texts=texts))
        receipt=dict(page=page,reference=str(source),reference_sha256=sha(source),canvas=canvas,native_size=canvas,
                     transform=dict(scale_xy=[1,1]),policy='web_full_source_at_native_pixels',reference_html_consumed=False)
        entry=dict(receipt=receipt,preflight=pre,review=dict(ocr_path=str(ocr),ocr_sha256=sha(ocr),source_only=True))
        rectangles=evidence.observe(Image.open(source).convert('RGB'))
        entry,changes=evidence.reconcile(entry,rectangles)
        save(folder/'OWNERSHIP.json',dict(changes=changes,entry=entry))
        tasks,measured=folder/'advance_tasks.json',folder/'advance_measurements.json'
        save(tasks,advances.inputs(entry))
        subprocess.run([node,str(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'),str(tasks),str(measured)],check=True,timeout=120)
        measured_data=read(measured); path=folder/'source_advances.json'
        save(path,advances.assemble(entry,measured_data['rows'],measured_data['browser_version']))
        advances.validated_chunk(entry,entry['preflight']['groups'],read(path))
        inputs[page]=dict(entry=entry,source_advances=str(path))
        plans[page]=dict(shallow=str(root/'shared-shallow'/page/'SHALLOW.json'))
        for f in (source,grouping,vision,ocr,path,folder/'OWNERSHIP.json'):bindings[str(f)]=sha(f)
        print('source prepared',page,len(pre['groups']),len(texts),flush=True)
    save(root/'SOURCES.json',inputs);save(root/'PROTOCOL.json',dict(cases=plans))
    bindings[str(root/'SOURCES.json')]=sha(root/'SOURCES.json')
    protocol=dict(status='authorized_prepared',authorization_reference='2026-11-10 user authorized continued generation optimization and expansion to20 sources.',
                  pages=cohort['extension10'],models=['gpt-5.6-luna'],input_bindings=bindings,
                  release_manifest=prior['release_manifest'],release_sha256=prior['release_sha256'],per_page_physical_cap=2,
                  scope='One shared shallow plan for each new source, supplied identically to both generation arms; old ten source plans reused.')
    manifest=root/'SHALLOW_PROTOCOL.json';save(manifest,protocol);digest=sha(manifest);proxy=system_proxy()
    def shallow(page):
        folder=root/'shared-shallow'/page;folder.mkdir(parents=True)
        entry=inputs[page]['entry']; groups=entry['preflight']['groups']
        with (folder/'process.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            client=ScopedClient(OfficialClient(folder,'gpt-5.6-luna',2,proxy),lock,manifest,digest,protocol,'gpt-5.6-luna','full')
            try:
                value,meta=stage(client,folder,page,'shallow',1,entry,groups,[('source viewport',Path(entry['receipt']['reference']))],model='gpt-5.6-luna')
                save(folder/'SHALLOW.json',value);save(folder/'RESULT.json',meta)
            finally:client.close()
        print('shallow prepared',page,flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:list(pool.map(shallow,cohort['extension10']))
    # Existing source preparation code is reused with explicit new input roots.
    previous_source,previous_plan=evidence.SOURCE,evidence.PREVIOUS
    try:
        evidence.SOURCE=evidence.PREVIOUS=root
        evidence.prepare(root/'generation-evidence',node)
    finally:evidence.SOURCE,evidence.PREVIOUS=previous_source,previous_plan
    bound=read(root/'generation-evidence/BINDINGS.json')
    bound.update(bindings)
    for f in (manifest,root/'PROTOCOL.json',root/'COHORT.json'):bound[str(f)]=sha(f)
    save(root/'generation-evidence/BINDINGS.json',bound)
    save(root/'READY.json',dict(pages=cohort['pages'],sources=str(root/'generation-evidence/SOURCES.json'),reference_html_read=False,
                                old10_used_for_development=cohort['original10'],extension10_generation_not_started=cohort['extension10']))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('node');a=p.parse_args()
    prepare(a.root.resolve(),a.node)
