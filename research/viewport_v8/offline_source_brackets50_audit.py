"""Independent source coverage, measured brackets and unchanged-history audit."""
from pathlib import Path
from collections import Counter
from copy import deepcopy
from viewport_v4.common import ROOT,read,sha,now
from viewport_v4.live import ocr_evidence
from .source_advance_evidence_v3 import validated_chunk
from .source_advance_evidence_v1 import source_binding
from .offline_branch_capacity46 import save

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD=OUT/'fixed20-within-model-study-18-inputbinding1'
D=OUT/'offline-source-brackets50-local-recovery1'


def run():
    p,r=read(D/'PROTOCOL.json'),read(D/'RESULTS.json')
    assert all(sha(f)==h for f,h in p['inputs'].items())
    assert r['source_rows']==740 and r['measurements']==25160 and r['new_measurements']==0
    recovery=read(D/'RECOVERY.json');assert recovery['new_measurements']==0
    assert all(sha(f)==h for f,h in recovery['original_bindings'].items())
    assert (D/'MEASUREMENTS.json').resolve()==Path(recovery['original'])/'MEASUREMENTS.json'
    measured=read(D/'MEASUREMENTS.json');assert measured['network_attempts']==0
    tasks=read(D/'INPUTS.json');mt={m['id']:m for m in measured['rows']}
    assert len(tasks)==len(mt)==len(measured['rows'])==25160
    for t in tasks:
        m=mt[t['id']];assert len(m['lines'])==1
        assert all(m['lines'][0][k]==v for k,v in t['lines'][0].items())
    sources=read(OLD/'SOURCES.json');coverage=0;status=Counter();checks=[];old_parity=0
    for page in p['pages']:
        cache=read(D/(page+'.json'));entry=sources[page]
        assert cache['binding']==p['source_bindings'][page]==source_binding(entry)
        original=ocr_evidence(entry)
        expected={(gid,s['source_ocr_id']):s for gid,rows in original.items() for s in rows
                  if s['text'].strip() and '\n' not in s['text'] and '\r' not in s['text']}
        actual={(gid,s['source_ocr_id']):s for gid,rows in cache['groups'].items() for s in rows}
        assert actual.keys()==expected.keys();coverage+=len(actual)
        old=read(OUT/'offline-source-advance42'/(page+'.json'))
        old_by_id={(gid,s['source_ocr_id']):s for gid,rows in old['groups'].items() for s in rows}
        assert old_by_id.keys()==expected.keys()
        for (gid,ident),row in actual.items():
            source=expected[gid,ident];assert row['text']==source['text'] and row['source_box_xyxy']==source['canonical_box']
            assert len(row['reference_advances'])==34
            for i,a in enumerate(row['reference_advances']):
                assert a['style']==p['reference_styles'][i]
                assert a['advance_css_px']==mt[f'{page}/{gid}:{ident}:{i}']['lines'][0]['advance']
            width=source['canonical_box'][2]-source['canonical_box'][0]
            for weight,b in row['width_brackets'].items():
                data=[(a['style']['fontSize'],a['advance_css_px']) for a in row['reference_advances'] if a['style']['fontWeight']==weight]
                lower=[a for a in data if a[1]<=width];upper=[a for a in data if a[1]>=width]
                expected_lower=list(max(lower,key=lambda a:a[0])) if lower else None
                expected_upper=list(min(upper,key=lambda a:a[0])) if upper else None
                assert b['lower']==expected_lower and b['upper']==expected_upper
                label='bracketed' if lower and upper else 'below_measured_range' if not lower else 'above_measured_range'
                assert b['status']==label;status[label]+=1
            for a in old_by_id[gid,ident]['reference_advances']:
                current=next(x for x in row['reference_advances'] if x['style']==a['style'])
                assert current==a;old_parity+=1
        validated_chunk(entry,entry['preflight']['groups'],cache)
        # Actual source-cache corruption must not become a silent prompt change.
        corrupted=deepcopy(cache)
        first=next(v[0] for v in corrupted['groups'].values() if v)
        first['width_brackets']['400']['status']='invented'
        try:validated_chunk(entry,entry['preflight']['groups'],corrupted)
        except AssertionError:pass
        else:raise AssertionError('CORRUPT_DERIVED_BRACKET_ACCEPTED')
        checks.append({'page':page,'source_rows':len(actual),'binding_and_all_brackets_verified':True,
                       'tampered_bracket_rejected':True})
    assert coverage==740 and old_parity==2960 and dict(status)==r['bracket_status_per_source_row_weight']
    receipts=r['transport_checks'];assert len(receipts)==60
    expected={(m,page) for m in ('glm-5.3-flash','deepseek-v4.1-flash','gpt-5.6-terra') for page in p['pages']}
    assert {(c['model'],c['page']) for c in receipts}==expected
    assert all(c['schema_images_model_budget_unchanged'] and c['shallow_request_exactly_unchanged'] and not c['request_sent'] for c in receipts)
    histories={}
    for f in [OLD/'FREEZE.json',OUT/'openai-unified-probe37/FREEZE.json',OUT/'openai-source-advance-probe44/FREEZE.json',
              OUT/'offline-branch-width47/FREEZE.json',OUT/'offline-wrapper-translation48/FREEZE.json',
              OUT/'offline-preaccept-capacity49/FREEZE.json',
              ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']:
        b=read(f);b=b.get('bindings',b);assert all(sha(k)==v for k,v in b.items());histories[str(f)]=len(b)
    save(D/'AUDIT_REPORT.json',{'created':now(),'source_rows':coverage,'measurements':25160,'old_measurement_parity':old_parity,
        'source_checks':checks,'bracket_status':dict(status),'actual_request_transport_checks':receipts,
        'saved_correction_transport_checks':sum(c['saved_correction_exactly_unchanged'] for c in receipts),
        'new_prompt_bytes_total':sum(c['new_block_bytes'] for c in receipts),'old_prompt_bytes_total':sum(c['old_block_bytes'] for c in receipts),
        'token_counts_not_estimated':True,'historical_hash_counts':histories,'new_api_calls':0,'new_renders':0,
        'new_measurements_in_recovery':0,'online_effectiveness_unverified':True,
        'bindings':{str(f):sha(f) for f in [Path(__file__),D/'PROTOCOL.json',D/'RESULTS.json',D/'RECOVERY.json']}})
    print({'source_rows':coverage,'old_exact_parity':old_parity,'requests_checked':len(receipts),
           'saved_correction_checks':sum(c['saved_correction_exactly_unchanged'] for c in receipts)})


if __name__=='__main__':run()
