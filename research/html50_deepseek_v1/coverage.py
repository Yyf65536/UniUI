"""Source-only text ownership coverage, before DSL generation or any render."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import subprocess
from viewport_v4.common import ROOT,read,save,sha
from viewport_v4.live import ocr_evidence
from viewport_v4.topology import assign,validate
from viewport_v8 import source_advance_evidence_v3 as advances
from paper_pipeline_html_v1 import generation_evidence as evidence
from .prepare import NODE
from .source_recovery import OUT


def improve(entry):
    entry=deepcopy(entry);pre=entry['preflight'];w,h=pre['canvas'];groups=pre['groups'];table={g['id']:g for g in groups}
    original={r['source_ocr_id']:gid for gid,rows in ocr_evidence(entry).items() for r in rows}
    assert not pre['topology']['layers'],'OVERLAY_REQUIRES_SEPARATE_COVERAGE_RULE'
    # Expand whitespace context to the full existing partition. No group is added or removed.
    assign(pre['topology']['flow'],[0,0,w,h],table,pad=h)
    for g in groups:g['native_box']=list(g['box'])
    changes=[];unresolved=[]
    for t in read(entry['review']['ocr_path'])['texts']:
        if t['id'] in original:continue
        box=[t['column_min'],t['row_min'],t['column_max'],t['row_max']]
        owners=[g for g in groups if all([box[0]>=g['box'][0],box[1]>=g['box'][1],box[2]<=g['box'][2],box[3]<=g['box'][3]])]
        if len(owners)!=1:
            unresolved.append(dict(source_ocr_id=t['id'],box=box,reason='OCR_ROW_CROSSES_FIXED_PARTITION'));continue
        g=owners[0];before=list(g['core_box']);after=[min(before[0],box[0]),min(before[1],box[1]),max(before[2],box[2]),max(before[3],box[3])]
        g.setdefault('original_source_core',before)
        g['core_box']=after;g['native_core_box']=after
        changes.append(dict(source_ocr_id=t['id'],group=g['id'],before=before,after=after,source_box=box))
    def update(node):
        if node['kind']=='group':node['core_box']=table[node['id']]['core_box']
        else:
            for c in node['children']:update(c)
            node['core_box']=evidence.union([c['core_box'] for c in node['children']])
    update(pre['topology']['flow'])
    for g in groups:g['region_rule']='Source-only full partition context plus orphan OCR contained wholly in that partition; no semantic names or original assignments changed.'
    validate(pre['topology'],groups,pre['canvas'])
    after={r['source_ocr_id']:gid for gid,rows in ocr_evidence(entry).items() for r in rows}
    assert all(after.get(k)==v for k,v in original.items()),'EXISTING_OCR_OWNERSHIP_CHANGED'
    assert set(original)<=set(after)
    return entry,dict(original_owned=len(original),covered_after=len(after),recovered=len(after)-len(original),
        changes=changes,unresolved=unresolved,existing_assignments_preserved=True,group_count_unchanged=True)


def main():
    dest=OUT/'coverage-v1';dest.mkdir(exist_ok=True);source=read(OUT/'SOURCES.json');cohort=read(OUT/'COHORT.json')
    def one(page):
        folder=dest/page;folder.mkdir(exist_ok=True);entry,proof=improve(source[page]['entry'])
        save(folder/'COVERAGE.json',proof);save(folder/'ENTRY.json',entry)
        tasks=folder/'TASKS.json';measured=folder/'MEASURED.json';save(tasks,advances.inputs(entry))
        if not measured.exists():subprocess.run([NODE,str(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'),str(tasks),str(measured)],check=True,capture_output=True,timeout=180)
        data=read(measured);ev=folder/'source_advances.json';save(ev,advances.assemble(entry,data['rows'],data['browser_version']))
        advances.validated_chunk(entry,entry['preflight']['groups'],read(ev))
        return page,dict(entry=entry,source_advances=str(ev)),proof
    with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(one,cohort['pages']))
    save(dest/'SOURCES.json',{p:s for p,s,_ in rows})
    save(dest/'PROTOCOL.json',read(OUT/'PROTOCOL.json'))
    ge=dest/'generation-evidence'
    if not ge.exists():
        a,b=evidence.SOURCE,evidence.PREVIOUS
        try:evidence.SOURCE=evidence.PREVIOUS=dest;evidence.prepare(ge,NODE)
        finally:evidence.SOURCE,evidence.PREVIOUS=a,b
    save(dest/'COHORT.json',cohort)
    from html_generation_v5.prepare_fonts_v6 import run
    ext=OUT/'coverage-fonts-v1'
    if not ext.exists():run(dest,ext,NODE)
    save(dest/'AUDIT.json',dict(status='offline_source_coverage_complete',rows=[dict(page=p,**proof) for p,_,proof in rows],
        new_api_calls=0,raw_control_inputs_unchanged=True,prompt_and_compiler_unchanged=True,
        original_assignments_preserved=True,full_coverage_claim=all(not proof['unresolved'] for _,_,proof in rows),
        limitation='Geometric ownership, not human semantic ground truth. Unresolved crossing lines remain explicitly reported.'))
    print('COVERAGE',sum(x['recovered'] for _,_,x in rows),'recovered;',sum(len(x['unresolved']) for _,_,x in rows),'unresolved',flush=True)


if __name__=='__main__':main()
