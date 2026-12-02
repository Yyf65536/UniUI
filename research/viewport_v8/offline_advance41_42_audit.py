"""Independent arithmetic, immutable history and real request-transport audit."""
from pathlib import Path
from copy import deepcopy
from collections import Counter
import json,re
from viewport_v4.common import ROOT,read,sha,now
from .offline_text_advance41 import OUT,OLD,PROBE,save
from .source_advance_evidence_v1 import inputs,assemble
from .source_advance_evidence_v2 import validated_chunk
from .producer_v12 import request,PREFIX
from .producer_v11 import request as previous


def run():
    a=OUT/'offline-text-advance41';b=OUT/'offline-source-advance42'
    r=read(a/'RESULTS.json');p=read(a/'PROTOCOL.json');protocol=read(OLD/'PROTOCOL.json')
    expected={(m,page,arm) for m in protocol['models'] for page in protocol['pages'] for arm in ('raw','full')}
    expected|={('gpt-5.6-terra',page,'probe37_initial') for page in ('373','21')}
    assert len(r['cells'])==82 and {(c['model'],c['page'],c['arm']) for c in r['cells']}==expected
    assert sum(c['status']=='unavailable' for c in r['cells'])==4
    hashes={**p['inputs'],**read(OUT/'offline-text-layout38/RESULTS.json')['inputs']}
    assert all(sha(f)==h for f,h in hashes.items())
    tasks=read(a/'MEASUREMENT_INPUTS.json');measured=read(a/'MEASUREMENTS.json')
    assert len(tasks)==len(measured['rows'])==2308 and measured['network_attempts']==0
    by_id={m['id']:m for m in measured['rows']};task_ids={t['id']:t for t in tasks};parity=[];wrapped=[]
    original_rows={(c['model'],c['page'],c['arm']):c for c in read(OUT/'offline-text-layout38/RESULTS.json')['rows']}
    for cell in r['cells']:
        before=original_rows[(cell['model'],cell['page'],cell['arm'])]
        if cell['status']=='unavailable':assert not cell['observations'];continue
        original={t['node']:t for t in read(before['diagnostic'])['text_nodes'] if t['status']=='measured'}
        assert {o['node'] for o in cell['observations']}==original.keys()
        for o in cell['observations']:
            t=original[o['node']];m=by_id[o['measurement_id']];task=task_ids[m['id']]
            assert task['style']==t['requested_style']==o['accepted_style']
            assert o['computed']==m['computed'] and o['text']==t['text']
            assert float(m['computed']['fontSize'].removesuffix('px'))==t['requested_style']['fontSize']
            style=t['requested_style']
            width=float(t['rendered']['css']['width'].removesuffix('px'))-style.get('paddingLeft',0)-style.get('paddingRight',0)-2*style.get('borderWidth',0)
            assert width==o['content_width']
            exact=lambda s:re.sub(r'\s+','',s)
            assert o['source_text_exact']==(exact(''.join(s['text'] for s in t['source_lines']))==exact(t['text']))
            assert len(o['line_advances'])==len(m['lines'])==len(task['lines'])
            for line,raw,inp in zip(o['line_advances'],m['lines'],task['lines']):
                assert {k:v for k,v in line.items() if k!='classification'}==raw
                assert all(raw[k]==v for k,v in inp.items())
                if width<=0:expected_class='insufficient_measurement'
                elif not o['source_text_exact']:expected_class='text_mismatch_requires_source_review'
                elif line['advance']>o['group_width']+1:expected_class='source_line_cannot_fit_group_at_accepted_font'
                elif line['advance']>width+1:expected_class='current_content_track_too_narrow'
                elif (o['extra_lines'] or 0)>0:expected_class='line_break_or_other_layout_cause_unresolved'
                else:expected_class='no_intrinsic_width_shortfall'
                assert line['classification']==expected_class
            authored=[l for l in m['lines'] if l['kind']=='authored']
            if o['render_lines']==1 and len(authored)==1:
                boxes=t['rendered_line_boxes'];advance=max(x[2] for x in boxes)-min(x[0] for x in boxes)
                parity.append(abs(advance-authored[0]['advance']));assert parity[-1]==o['saved_capture_advance_error']
            if (o['extra_lines'] or 0)>0:wrapped.append(o)
    assert len(parity)==2144 and max(parity)==0 and len(wrapped)==128
    save(a/'AUDIT_REPORT.json',{'created':now(),'cells':82,'unavailable':4,'measured_nodes':2308,
        'wrapped_nodes':128,'exact_intrinsic_capture_parity_nodes':len(parity),'max_parity_error':max(parity),
        'input_bindings_verified':len(hashes),'all_saved_styles_and_source_bindings_preserved':True,
        'new_api_calls':0,'screen_rerenders':0,'not_a_new_performance_result':True})

    sp=read(b/'PROTOCOL.json');sr=read(b/'RESULTS.json');sm=read(b/'MEASUREMENTS.json');si=read(b/'INPUTS.json')
    assert sha(ROOT/'research/viewport_v8/source_advance_evidence_v1.py')==sp['adapter_implementation_sha256']
    assert sha(ROOT/'research/viewport_v8/measure_text_advance_v1.cjs')==sp['measurement_implementation_sha256']
    sources=read(OLD/'SOURCES.json');assert sp['pages']==protocol['pages']
    assert len(si)==len(sm['rows'])==2960 and sm['network_attempts']==0
    rows_by_page={s['page']:s for s in sr['rows']};receipts=[]
    for page in protocol['pages']:
        entry=sources[page];cache=read(b/(page+'.json'))
        assert sha(b/(page+'.json'))==rows_by_page[page]['sha256']
        actual=[dict(row,id=row['id'].split('/',1)[1]) for row in si if row['id'].startswith(page+'/')]
        assert actual==inputs(entry),'SOURCE_ONLY_INPUT_MISMATCH'
        measurements=[dict(row,id=row['id'].split('/',1)[1]) for row in sm['rows'] if row['id'].startswith(page+'/')]
        assert assemble(entry,measurements,sm['browser_version'])==cache
        full_evidence=validated_chunk(entry,entry['preflight']['groups'],cache)
        assert sum(len(v) for v in full_evidence.values())==rows_by_page[page]['source_lines']
        for model in protocol['models']:
            parent=OLD/model/'full'/('page-'+page);sh=read(parent/'shallow.json')
            chunk=entry['preflight']['groups'][:4];ids={g['id'] for g in chunk}
            sub=dict(sh,groups=[g for g in sh['groups'] if g['id'] in ids])
            images=[('canonical application viewport',Path(entry['receipt']['reference']))]
            images += [(g['id']+' canonical crop',parent/'crops'/(g['id']+'.png')) for g in chunk]
            body,bindings=request(model,'local',entry,chunk,images,sub,source_advances=cache)
            baseline,oldbindings=previous(model,'local',entry,chunk,images,sub)
            normalized=deepcopy(body);block=normalized['input'][0]['content'].pop()
            assert PREFIX in block['text'] and json.loads(block['text'].split(PREFIX)[1])=={g:full_evidence[g] for g in ids}
            assert normalized==baseline and bindings==oldbindings,'UNRELATED_REQUEST_CHANGE'
            receipts.append({'model':model,'page':page,'group_ids':[g['id'] for g in chunk],
                'source_payload_bytes':len(block['text'].encode()),'unchanged_schema_model_images_budget':True,
                'request_sent':False,'source_cache_sha256':sha(b/(page+'.json'))})
    hc={}
    for f in [OLD/'FREEZE.json',PROBE/'FREEZE.json',ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        h=read(f);h=h.get('bindings',h);assert all(sha(path)==digest for path,digest in h.items());hc[str(f)]=len(h)
    impl=[ROOT/'research/viewport_v8'/f for f in ['producer_v12.py','source_advance_evidence_v2.py','offline_advance41_42_audit.py']]
    save(b/'AUDIT_REPORT.json',{'created':now(),'source_pages':20,'source_ocr_group_rows':740,'reference_measurements':2960,
        'actual_request_transport_checks':receipts,'historical_hash_counts':hc,
        'source_adapter_version':'v1 immutable source cache; v2 local-coordinate prompt view',
        'implementation_bindings':{str(f):sha(f) for f in impl},'new_api_calls':0,'screen_rerenders':0,
        'no_accepted_font_or_layout_mutation':True,'online_first_generation_effect_unverified':True,
        'future_comparison_requirement':'Any new within-model full/direct comparison must disclose and equalize source-reference preprocessing; this is not an isolated DSL contribution.'})
    print({'audit41':'passed','audit42':'passed','request_transport_checks':len(receipts),'historical':hc})


if __name__=='__main__':run()
