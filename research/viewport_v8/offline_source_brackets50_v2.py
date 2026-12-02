"""Versioned local recovery: reuse50 measurements; account for OCR-empty groups."""
from pathlib import Path
from copy import deepcopy
from collections import Counter
import json,subprocess
from viewport_v4.common import ROOT,read,sha,now
from .offline_branch_capacity46 import save,NODE
from .source_advance_evidence_v3 import inputs,assemble,validated_chunk,compact,STYLES
from .source_advance_evidence_v1 import source_binding
from .producer_v14 import request,PREFIX
from .producer_v13 import request as previous,PREFIX as PREVIOUS_PREFIX

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
ORIGINAL=OUT/'offline-source-brackets50'
D=OUT/'offline-source-brackets50-local-recovery1'


def run():
    D.mkdir(exist_ok=False)
    sources=read(OLD/'SOURCES.json');pages=read(OLD/'PROTOCOL.json')['pages'];assert len(pages)==20
    script=ROOT/'research/viewport_v8/measure_text_advance_v1.cjs'
    files=[Path(__file__),script,OLD/'SOURCES.json',OLD/'PROTOCOL.json',
           ROOT/'research/viewport_v8/source_advance_evidence_v3.py',ROOT/'research/viewport_v8/producer_v14.py']
    bindings={str(f):sha(f) for f in files}
    history=read(ORIGINAL/'FREEZE.json');assert all(sha(f)==h for f,h in history.items())
    bindings.update(history)
    source_bindings={p:source_binding(sources[p]) for p in pages}
    tasks=[]
    for page in pages:tasks += [dict(t,id=page+'/'+t['id']) for t in inputs(sources[page])]
    assert len(tasks)==740*len(STYLES)==25160
    save(D/'PROTOCOL.json',{'created':now(),'pages':pages,'reference_styles':STYLES,'inputs':bindings,
        'source_bindings':source_bindings,'new_api_calls':0,'screen_rerenders':0,
        'generated_outputs_used_for_source_measurement':False,'source_font_known':False,
        'selection':'fixed measured grid; bracketing source OCR width, not score search or required font size',
        'acceptance_thresholds_unchanged':True,'initial_local_prompt_only':True})
    save(D/'INPUTS.json',tasks)
    assert tasks==read(ORIGINAL/'INPUTS.json')
    assert source_bindings==read(ORIGINAL/'PROTOCOL.json')['source_bindings']
    (D/'MEASUREMENTS.json').symlink_to(ORIGINAL/'MEASUREMENTS.json')
    measured=read(D/'MEASUREMENTS.json');assert measured['network_attempts']==0 and len(measured['rows'])==len(tasks)
    save(D/'RECOVERY.json',{'original':str(ORIGINAL),'original_bindings':history,'measurement_reused':len(tasks),'new_measurements':0,'new_api_calls':0,'scope':'Only handle absent OCR-empty old cache groups; no reference values changed.'})
    rows=[];parity=0;status=Counter();outside_old=0
    for page in pages:
        selected=[dict(r,id=r['id'].split('/',1)[1]) for r in measured['rows'] if r['id'].startswith(page+'/')]
        cache=assemble(sources[page],selected,measured['browser_version'])
        evidence=validated_chunk(sources[page],sources[page]['preflight']['groups'],cache)
        assert cache['binding']==source_bindings[page]
        old=read(OUT/'offline-source-advance42'/(page+'.json'))
        for gid,values in evidence.items():
            if gid not in old['groups']:
                assert not values,'MISSING_NONEMPTY_OLD_GROUP'
                continue
            originals={r['source_ocr_id']:r for r in old['groups'][gid]}
            for row in values:
                prior=originals[row['source_ocr_id']]
                assert row['text']==prior['text'] and row['source_box_xyxy']==prior['source_box_xyxy']
                key=lambda s:(s['fontFamily'],s['fontSize'],s['fontWeight'])
                widths={key(r['style']):r['advance_css_px'] for r in row['reference_advances']}
                for a in prior['reference_advances']:
                    assert widths[key(a['style'])]==a['advance_css_px'];parity+=1
                for b in row['width_brackets'].values():
                    status[b['status']]+=1
                    if b['upper'] and b['upper'][0]<12:outside_old+=1
        save(D/(page+'.json'),cache)
        rows.append({'page':page,'source_rows':sum(len(v) for v in evidence.values()),'cache':str(D/(page+'.json')),
                     'sha256':sha(D/(page+'.json'))})
    assert parity==2960
    # Construct real bodies locally without a client, credentials, or transport.
    receipts=[];models=['glm-5.3-flash','deepseek-v4.1-flash','gpt-5.6-terra']
    for page in pages:
        entry=sources[page];cache=read(D/(page+'.json'));oldcache=read(OUT/'offline-source-advance42'/(page+'.json'))
        for model in models:
            parent=OLD/(model if model!='gpt-5.6-terra' else 'deepseek-v4.1-flash')/'full'/('page-'+page)
            sh=read(parent/'shallow.json');chunk=entry['preflight']['groups'][:3];ids={g['id'] for g in chunk}
            sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
            images=[('canonical application viewport',Path(entry['receipt']['reference']))]
            images += [(g['id']+' canonical crop',parent/'crops'/(g['id']+'.png')) for g in chunk]
            args=(model,'local',entry,chunk,images,sub)
            body,ib=request(*args,source_advances=cache);old,ob=previous(*args,source_advances=oldcache)
            newblock=next(b for b in body['input'][0]['content'] if b['type']=='input_text' and PREFIX in b['text'])
            oldblock=next(b for b in old['input'][0]['content'] if b['type']=='input_text' and PREVIOUS_PREFIX in b['text'])
            normalized=deepcopy(body);normalized['input'][0]['content'][body['input'][0]['content'].index(newblock)]=oldblock
            assert normalized==old and ib==ob
            plan=json.loads(body['input'][0]['content'][0]['text'].split('SOURCE_AND_PLAN=',1)[1])
            table=json.loads(newblock['text'].split(PREFIX,1)[1]);assert table==compact(validated_chunk(entry,chunk,cache),plan)
            shallow_args=(model,'shallow',entry,entry['preflight']['groups'][:12],images[:1])
            assert request(*shallow_args)==previous(*shallow_args)
            correction=parent/'local-01/CORRECTION_CONTEXT.json';correction_checked=False
            if correction.exists():
                context=read(correction)
                assert request(*args,repair=context)==previous(*args,repair=context)
                correction_checked=True
            receipts.append({'model':model,'page':page,'first_local_group_ids':[g['id'] for g in chunk],
                'new_block_bytes':len(newblock['text'].encode()),'old_block_bytes':len(oldblock['text'].encode()),
                'schema_images_model_budget_unchanged':True,'shallow_request_exactly_unchanged':True,
                'saved_correction_exactly_unchanged':correction_checked,'request_sent':False})
    assert len(receipts)==60 and all(sha(f)==h for f,h in bindings.items())
    save(D/'RESULTS.json',{'created':now(),'rows':rows,'source_rows':740,'measurements':len(tasks),'new_measurements':0,'measurement_reused_from':str(ORIGINAL),
        'old_12_14_measurements_exact_parity':parity,'bracket_status_per_source_row_weight':dict(status),
        'brackets_with_upper_size_below12':outside_old,'transport_checks':receipts,
        'new_api_calls':0,'screen_rerenders':0,'no_generated_font_or_style_changed':True,
        'online_effectiveness_unverified':True,'not_integrated_into_closed_study':True})
    print({'source_rows':740,'measurements':len(tasks),'new_measurements':0,'measurement_reused_from':str(ORIGINAL),'old_parity':parity,'status':dict(status),
           'upper_below12':outside_old,'constructed_requests':len(receipts)})


if __name__=='__main__':run()
