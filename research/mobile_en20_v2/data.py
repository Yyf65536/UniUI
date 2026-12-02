"""Freeze new source-only inputs, with no generated screen or score input."""
import os,subprocess,math
from pathlib import Path
from .common import ROOT,N,MODEL,read,save,sha,now
from viewport_v2.dsl import groups_native
from viewport_v4.topology import adapt
from viewport_v4.live import ocr_evidence
from viewport_v4.common import NODE
from viewport_v8.source_advance_evidence_v3 import inputs,assemble,validated_chunk

ARMS=['image_only','raw_perception','raw_perception_budget','no_visual_feedback','full']

def prepare():
    if (N/'PREPARED.json').exists():return
    assert read(N/'SOURCE_PROGRESS.json')['status']=='complete'
    cohort=read(N/'COHORT.json');sources={};raw={};gold={};tasks=[];status={}
    for receipt in cohort['receipts']:
        p=receipt['page'];ocr=N/'detection/ocr'/f'{p}.json';uied=N/'detection/uied'/f'{p}.json'
        review=dict(ocr_path=str(ocr),ocr_sha256=sha(ocr),source_only=True)
        result=read(N/'grouping'/p/'RESULT.json');w,h=receipt['native_content_size']
        generic=[dict(name='Complete application viewport',boundingBox=dict(x1=0,y1=0,x2=w,y2=h))]
        def topology(gs):return adapt(dict(groups=groups_native(gs,[w,h],receipt['canvas']),native_size=[w,h],canvas=receipt['canvas'],valid=True),{})
        entry=dict(receipt=receipt,review=review,preflight=topology(generic))
        status[p]=dict(status='failed',failure_phase='source_grouping',upstream=result)
        if result['status']=='success':
            try:
                entry['preflight']=topology(read(result['final_json']))
                assigned={r['source_ocr_id'] for rows in ocr_evidence(entry).values() for r in rows}
                expected={r['id'] for r in read(ocr)['texts'] if r['content'].strip()}
                assert expected<=assigned,'SOURCE_OCR_OUTSIDE_ALL_GROUPS:'+str(sorted(expected-assigned))
                status[p]=dict(status='success',groups=len(entry['preflight']['groups']),upstream=result)
            except Exception as exc:
                status[p]=dict(status='failed',failure_phase='source_topology_or_coverage',error=type(exc).__name__+':'+str(exc),upstream=result)
                entry['preflight']=topology(generic)
        sources[p]=entry
        raw[p]=dict(ocr=read(Path(receipt['native_content']).parent/'vision.json'),uied=read(uied),coordinate_domain='native application viewport; original OCR observations and UIED retained in full',native_size=[w,h],canvas=receipt['canvas'],scale_xy=receipt['transform']['scale_xy'])
        # No manual control/semantic annotations exist for this new cohort.
        # Old evaluator's empty-anchor gate is ignored in publication reporting.
        gold[p]=dict(labels=[],controls=[],basis='not annotated; anchor/control pass excluded from report')
        for task in inputs(entry):task['id']=p+'/'+task['id'];tasks.append(task)
    save(N/'SOURCES.json',sources);save(N/'SOURCE_STATUS.json',status);save(N/'RAW_PERCEPTION.json',raw);save(N/'SOURCE_GOLD.json',gold)
    taskfile=N/'SOURCE_TEXT_TASKS.json';measurefile=N/'SOURCE_TEXT_MEASUREMENTS.json'
    if not taskfile.exists():save(taskfile,tasks)
    else:assert read(taskfile)==tasks
    if not measurefile.exists():
        subprocess.run([NODE,str(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'),str(taskfile),str(measurefile)],env=dict(os.environ,NODE_PATH=str(ROOT/'renderers/node_modules')),check=True)
    measured=read(measurefile);assert measured['network_attempts']==0
    bypage={p:[] for p in sources}
    for row in measured['rows']:
        p,row['id']=row['id'].split('/',1);bypage[p].append(row)
    evidence={p:assemble(entry,bypage[p],measured['browser_version']) for p,entry in sources.items()}
    for p,e in sources.items():validated_chunk(e,e['preflight']['groups'],evidence[p])
    save(N/'SOURCE_ADVANCES.json',evidence)
    expo=N/'expo'
    if not expo.exists():subprocess.run(['cp','-cR',str(ROOT/'outputs/viewport-v8-repair-ablation-20261105/offline-divider-axis-19/isolated-expo'),str(expo)],check=True)
    assert not expo.is_symlink()
    bindings=read(N/'SOURCE_PROTOCOL.json')['input_bindings'].copy()
    for name in ['SOURCES','SOURCE_STATUS','RAW_PERCEPTION','SOURCE_GOLD','SOURCE_ADVANCES','SOURCE_TEXT_MEASUREMENTS','SOURCE_RESULTS','VIEWPORT_AUDIT','PRESERVED_SOURCE_V1']:
        f=N/(name+'.json');bindings[str(f)]=sha(f)
    for r in status.values():
        if r['upstream']['status']=='success':
            f=r['upstream']['final_json'];bindings[f]=sha(f)
    for package in ['mobile_en20_v1','mobile_paper20_v1','paper_pipeline_v1','paper_pipeline_v1_1']+[f'viewport_v{i}' for i in range(2,9)]:
        for f in (ROOT/'research'/package).glob('*'):
            if f.is_file():bindings[str(f)]=sha(f)
    for f in (ROOT/'src/uniui').glob('*.py'):bindings[str(f)]=sha(f)
    for f in (ROOT/'renderers').glob('*.js'):bindings[str(f)]=sha(f)
    for name in ('package.json','package-lock.json','tsconfig.json','app.json'):
        f=expo/name;bindings[str(f)]=sha(f)
    from html_generation_v5.length_policy_v2 import LADDERS
    protocol=dict(run_root=str(N),models=[MODEL],pages=cohort['pages'],arms=ARMS,length_ladders=LADDERS,official_protocol=str(N/'OFFICIAL_PROTOCOL.json'),input_bindings=bindings,
        logical_cap=650,physical_cap=950,source_subcap=dict(logical=300,physical=450),downstream_global_caps_include_source=True,
        created=now(),selection='first20 sorted original filenames fixed before any model output',viewport='User-mandated uniform top96 native pixels removed from all20, including immersive. Reference375x642; RN-Web application-only render375x642, no system chrome/insets or second crop. Same explicit no-system-chrome prompt supplement in all downstream arms.',
        arms_definition=dict(image_only='one initial direct RN call, screenshot only',raw_perception='one initial direct RN call, screenshot and complete original OCR/UIED',raw_perception_budget='reuse raw initial response; bounded visual revisions, latest renderable result, never selected by score',no_visual_feedback='shared initial structured DSL, <=1 structural correction/stage, source adaptation; no model visual feedback or deterministic layout replay',full='same initial DSL, one whole-page visual revision plus source adaptation and deterministic layout replay'),
        raw_budget_ceiling={p:2*(math.ceil(status[p].get('groups',12)/12)+math.ceil(status[p].get('groups',12)/3)) for p in sources},
        structural_correction='DSL shallow/local at most one each; direct initial controls have none. Full visual revision no structural retry.',
        feedback_schedule='Mobile frozen whole-page visual revision, independent of initial structural correction; differs from HTML per-group shared second slot.',
        length_policy='Official HTML client: explicit output length escalates 32K/64K/128K/256K/384K; same input, no partial JSON continuation. Hard context/provider cap, permission, balance, policy stop globally.',
        metrics='frozen14; same-model paired comparisons; all20 per arm; common sets and per-metric n; no composite or score-based retry',
        failure_policy='source failures count against structured arms, retain all controls; execution/schema failures null metrics; not_run distinct',
        limits=['GUIGroup borrowed upstream, source calls accounted separately','RN-Web typecheck/render, not native-device testing','no manual semantic/control ground truth; anchor gate not a reported success criterion','Exact artwork/icons waived for all arms, footprints retained','20 newly collected pages, pilot; no claim of representative heldout sampling'],historical_results_unchanged=True)
    save(N/'PROTOCOL.json',protocol);save(N/'PROTOCOL_BINDING.json',dict(sha256=sha(N/'PROTOCOL.json')))
    matrix=[dict(model=MODEL,page=p,arm=a,status='not_run',metrics=None,render_folder=None,first_generation_success=None) for p in sources for a in ARMS]
    save(N/'MATRIX.json',matrix);save(N/'PREPARED.json',dict(created=now(),rows=100,source_success=sum(v['status']=='success' for v in status.values()),new_downstream_calls=0))

if __name__=='__main__':prepare()
