"""Source-only interventions. No generated output or score is an input."""
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha
from viewport_v8.source_advance_evidence_v3 import inputs, assemble, validated_chunk

O = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD = O/'fixed20-within-model-study-18-inputbinding1'
CACHE = O/'offline-source-brackets50-local-recovery1'
N = ROOT/'outputs/mobile-paper20-factorial-20261110'


def ungroup(entry):
    e=deepcopy(entry); w,h=e['preflight']['canvas']; nw,nh=e['receipt']['native_content_size']
    g=dict(id='g01', name='Complete application viewport', description='All visible application content. Infer its complete hierarchy from the source; no functional decomposition is supplied.',
           box=[0,0,w,h],core_box=[0,0,w,h],native_box=[0,0,nw,nh],native_core_box=[0,0,nw,nh],region_rule='One complete source frame; no content removed')
    e['preflight']['groups']=[g]
    e['preflight']['topology']=dict(flow=dict(kind='group',id='g01',box=g['box'],core_box=g['core_box']),layers=[])
    return e


def original_raw(entry):
    ocr=Path(entry['review']['ocr_path']); uied=ocr.parent.parent/'uied'/ocr.name
    # Raw documents are serialized in their original order, with no filtering.
    return dict(ocr_path=str(ocr),ocr=read(ocr),uied_path=str(uied),uied=read(uied),
                coordinate_domain='native application viewport before scaling',
                native_size=entry['receipt']['native_content_size'],canvas=entry['receipt']['canvas'],
                scale_xy=entry['receipt']['transform']['scale_xy'])


def prepare_sources():
    import subprocess, os
    from viewport_v4.common import NODE
    sources=read(OLD/'SOURCES.json'); pages=read(OLD/'PROTOCOL.json')['pages']
    assert len(pages)==20 and set(sources)==set(pages)
    N.mkdir(parents=True,exist_ok=False);save(N/'SOURCES.json',sources)
    save(N/'SOURCE_GOLD.json',read(OLD/'SOURCE_GOLD.json'))
    variants={p:{'G1':sources[p],'G0':ungroup(sources[p])} for p in pages}
    save(N/'SOURCE_VARIANTS.json',variants)
    raw={p:original_raw(sources[p]) for p in pages}; save(N/'RAW_PERCEPTION.json',raw)
    old=read(CACHE/'MEASUREMENTS.json'); measurements={}
    for r in old['rows']:
        page,rest=r['id'].split('/',1); line=r['lines'][0]
        measurements[(page,line['source_ocr_id'],rest.rsplit(':',1)[1])]=r
    missing=[]; remapped={p:[] for p in pages}
    for p in pages:
        for task in inputs(variants[p]['G0']):
            line=task['lines'][0]; key=(p,line['source_ocr_id'],task['id'].rsplit(':',1)[1])
            if key in measurements:
                r=deepcopy(measurements[key]); r['id']=task['id']
                assert r['lines'][0]['text']==line['text'] and r['lines'][0]['source_box']==line['source_box']
                r['lines'][0]['group']='g01'; remapped[p].append(r)
            else:
                task=deepcopy(task);task['id']=p+'/'+task['id'];missing.append(task)
    if missing:
        save(N/'MISSING_SOURCE_MEASURE_TASKS.json',missing)
        env=dict(os.environ);env['NODE_PATH']=str(ROOT/'renderers/node_modules')
        subprocess.run([NODE,str(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'),str(N/'MISSING_SOURCE_MEASURE_TASKS.json'),str(N/'MISSING_SOURCE_MEASUREMENTS.json')],env=env,check=True)
        measured=read(N/'MISSING_SOURCE_MEASUREMENTS.json')
        assert measured['network_attempts']==0 and measured['browser_version']==old['browser_version']
        for row in measured['rows']:
            p,row['id']=row['id'].split('/',1);remapped[p].append(row)
    evidence={}
    for p in pages:
        evidence[p]={'G1':read(CACHE/(p+'.json')),'G0':assemble(variants[p]['G0'],remapped[p],old['browser_version'])}
        for g in ('G0','G1'):
            e=variants[p][g];validated_chunk(e,e['preflight']['groups'],evidence[p][g])
        # G0 keeps every original OCR row with a positive-area source intersection.
        from viewport_v4.live import ocr_evidence
        a=ocr_evidence(sources[p]);b=ocr_evidence(variants[p]['G0'])
        assert {r['source_ocr_id'] for rows in a.values() for r in rows} <= {r['source_ocr_id'] for r in b['g01']}
    save(N/'SOURCE_ADVANCES.json',evidence)
    bindings={}
    for p,e in sources.items():
        for k in ('source','native_content','reference'):
            f=e['receipt'][k];assert sha(f)==e['receipt'][k+'_sha256'];bindings[f]=sha(f)
        for k in ('ocr_path','uied_path'):bindings[raw[p][k]]=sha(raw[p][k])
        bindings[str(CACHE/(p+'.json'))]=sha(CACHE/(p+'.json'))
    for f in N.glob('*.json'):bindings[str(f)]=sha(f)
    return pages,sources,bindings
