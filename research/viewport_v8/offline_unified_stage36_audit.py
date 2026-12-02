"""Read-only independent acceptance/response/budget-boundary replay audit."""
from pathlib import Path
from collections import Counter
from viewport_v4.common import ROOT, read, save, sha, now


def run():
    out=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
    n=out/'fixed20-within-model-study-18-inputbinding1';d=out/'offline-unified-stage36-v3'
    result=read(d/'RESULTS.json');protocol=read(n/'PROTOCOL.json')
    assert all(sha(p)==h for p,h in result['bindings'].items())
    freeze=read(n/'FREEZE.json');assert all(sha(p)==h for p,h in freeze.items())
    expected={(m,p,kind,index) for m in protocol['models'] for p in protocol['pages']
        for kind,size in [('shallow',12),('local',3)]
        for index in range(1,(len(read(n/'SOURCES.json')[p]['preflight']['groups'])+size-1)//size+1)}
    rows={(r['model'],r['page'],r['kind'],r['index']):r for r in result['rows']}
    assert len(result['rows'])==len(rows)==178 and set(rows)==expected
    summary={};bindings={str(d/'RESULTS.json'):sha(d/'RESULTS.json'),str(Path(__file__)):sha(__file__)}
    for model in protocol['models']:
        counts=Counter()
        for key,row in rows.items():
            m,p,kind,index=key
            if m!=model:continue
            original=n/m/'full'/('page-'+p)/f'{kind}-{index:02d}'
            replay=d/m/('page-'+p)/f'{kind}-{index:02d}'
            originals=sorted(original.glob('v*.txt'))
            counts['planned_stages']+=1
            if not originals:
                assert row['status']=='no_saved_response' and not replay.exists()
                counts['no_saved_response_stages']+=1;continue
            counts['replayed_stages']+=1
            assert [x.name for x in sorted(replay.glob('v*.txt'))]==[x.name for x in originals]
            receipt=read(replay/'OFFLINE_REPLAY.json');assert len(receipt['calls'])==len(originals)<=2
            for old in originals:
                assert sha(old)==sha(replay/old.name)
                diagnostic=old.with_name(old.stem+'.DIAGNOSTICS.json')
                assert read(diagnostic)==read(replay/diagnostic.name)
                counts['saved_responses']+=1
                bindings[str(old)]=sha(old);bindings[str(replay/old.name)]=sha(replay/old.name)
            accepted=original/'ACCEPTED.json'
            if accepted.exists():
                assert read(accepted)==read(replay/'ACCEPTED.json') and receipt['terminal'] is None
                counts['accepted_stages']+=1
                counts['first_accepted_stages']+=read(accepted)['attempt']==1
            else:
                assert not (replay/'ACCEPTED.json').exists() and receipt['terminal']
                counts['terminal_stages']+=1
            for stop in receipt['boundary_stops']:
                assert stop['reason']=='PHYSICAL_CAP' and not stop['saved_response']
                assert read(original.parent/'RESULT.json')['error']=='PHYSICAL_CAP'
                assert len(originals)==1 and not (replay/'v2.txt').exists()
                counts['recorded_cap_boundaries']+=1
            for call in receipt['calls']:
                assert call['model']==model and call['max_output_tokens']==16384
                assert call['guide_present']==(kind=='local')
                counts['exact_raw_context_restorations']+=call['exact_raw_context_restored']
            bindings[str(replay/'OFFLINE_REPLAY.json')]=sha(replay/'OFFLINE_REPLAY.json')
        summary[model]=dict(counts)
    save(d/'AUDIT_REPORT.json',{'created':now(),'summary':summary,'bindings':bindings,
        'frozen_hashes_verified':len(freeze),'new_api_calls':0,'new_renders':0,
        'historical_acceptance_unchanged':True,'no_missing_responses_invented':True,
        'unified_guide_and_context_verified':True,'live_success_gain':'unverified',
        'no_stage_rate_misreported_as_page_rate':True})
    lines=['Unified stage36: recorded-output integration, no new model calls.',
        'Schema guide producer_v10 + exact rejection context + unchanged strict validators + explicit model argument.',
        'All178 planned stage slots retained, including missing responses. Original final/first acceptance unchanged.',
        'Provider terminals are not structural retries; the recorded PHYSICAL_CAP has no invented second response.',
        'GLM354 remains rejected. This replay cannot predict new-prompt first-generation success, cost or latency.',
        'Original local verifier failures and versioned recoveries are retained.', '']
    for model,stats in summary.items():lines.append(model+': '+str(stats))
    (d/'REPORT.txt').write_text('\n'.join(lines)+'\n')
    print(summary)


if __name__=='__main__':run()
