"""Offline diagnostic composition; never promote hybrid code to first generation."""
from pathlib import Path
from collections import Counter
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v4.contracts import check_local
from viewport_v6.pipeline import emit_checked
from .source_layout import repair as orient
from .source_tracks import repair as gutters
from .feedback_v3 import replay
from .text_alignment import compare
from .replay import OUT


def audit(model):
    n=OUT/('stage-correction-5-'+model)
    protocol=read(n/'PROTOCOL.json');parent=Path(protocol['parent'])
    for folder in (parent,n):
        assert all(sha(p)==h for p,h in read(folder/'FREEZE.json').items())
    prefix=(parent/'requests.jsonl').read_bytes();ledger=(n/'requests.jsonl').read_bytes()
    assert len(prefix)==protocol['ledger_prefix_bytes'] and sha(parent/'requests.jsonl')==protocol['ledger_prefix_sha256']
    assert ledger.startswith(prefix)
    import json
    events=[json.loads(x) for x in ledger.splitlines()]
    started={x['request_id']:x for x in events if x['event']=='started'}
    closed=[x for x in events if x['event'] in ('completed','failed')]
    assert len(started)==len(closed)==len({x['request_id'] for x in closed})
    assert set(started)=={x['request_id'] for x in closed} and len(started)<=protocol['physical_cap_including_parent']
    for event in closed:
        assert event['model']==model
        if event['event']=='completed':
            assert event['response_model'] in ([model] if model.startswith('glm') else [model,'deepseek/deepseek-flash','deepseek-flash'])
            raw=read(event['response_file']);assert raw['model']==event['response_model']
    result=read(n/'RESULT.json')
    report={'created':now(),'counts_including_parent':dict(Counter(x['event'] for x in events)),
            'new_physical_requests':len(started)-protocol['parent_physical_requests'],
            'open_requests':0,'prefix_exact':True,'all_freezes_unchanged':True,
            'response_models':[x.get('response_model') for x in closed],
            'corrected_batch_valid':result['pipeline_valid'],
            'semantic_preservation':result.get('preservation'),
            'original_first_batch_failure_retained':True,'whole_page_first_generation':False}
    save(n/'AUDIT_REPORT.json',report)
    return report


def run():
    for model in ('glm-5.3-flash','deepseek-v4.1-flash'):audit(model)
    dest=OUT/'corrected-composition-6-glm-page2';dest.mkdir(exist_ok=False)
    base=OUT/'development-3-glm-5.3-flash'
    correction=OUT/'stage-correction-5-glm-5.3-flash'
    entry=read(base/'SOURCES.json')['2'];sh=read(base/'page-2/shallow.json')
    assert sh==read(correction/'PLANS.json')['2']['shallow']
    assert entry==read(correction/'SOURCES.json')['2']
    paths=[base/'SOURCES.json',base/'page-2/shallow.json',correction/'RESULT.json',correction/'v2.txt']
    locals_=[]
    for i in range(1,6):
        p=base/f'page-2/local-{i:02d}/ACCEPTED.json';paths.append(p)
        locals_.extend(read(p)['canonical']['locals'])
    result=read(correction/'RESULT.json');assert result['eligible_for_composition']
    locals_.extend(result['canonical']['locals'])
    local={'locals':locals_};check=check_local(local,sh,entry['preflight']['groups'])
    assert check['valid'],check['issues']
    binding={str(p):sha(p) for p in paths};save(dest/'INPUT_BINDING.json',binding)
    save(dest/'PROTOCOL.json',{'created':now(),'new_api_calls':0,'page':'2','model':'glm-5.3-flash',
        'scope':'diagnostic hybrid using development3 accepted batches1-5 plus stage4 initial batch6 corrected once in continuation5',
        'not_first_generation':True,'not_formal20':True,'old_results_unchanged':True,
        'selection':'all required groups in fixed order, no alternative response selected by score',
        'method':'strict compile, source orientation, minimum-track/axis feedback then one source gutter solution',
        'input_binding_sha256':sha(dest/'INPUT_BINDING.json')})
    first=dest/'assembled';initial=emit_checked(first,sh,local,entry['preflight'])
    first_positions=compare(entry,read(first/'render/GeneratedScreen.json'))
    sh2,loc2,proof=orient(sh,local,entry);save(dest/'ORIENTATION.json',proof)
    final=first
    if proof['changes']:
        final=dest/'orientation';emit_checked(final,sh2,loc2,entry['preflight'])
    final,result=replay(final,dest/'feedback',entry)
    sh2=read(final/'shallow.json');loc2=read(final/'local.json')
    loc3,proof=gutters(sh2,loc2,entry,read(final/'render/GeneratedScreen.json')['diagnostics'])
    save(dest/'GUTTERS.json',proof)
    if proof['changes']:
        final=dest/'source-gutters';result=emit_checked(final,sh2,loc3,entry['preflight'])
    assert all(sha(p)==h for p,h in binding.items())
    save(dest/'RESULT.json',{'model':'glm-5.3-flash','page':'2','new_api_calls':0,
         'first_generation':False,'composition_scope':'mixed version diagnostic, not formal sample',
         'initial_geometry':initial,'final_geometry':result,'first_positions':first_positions,
         'final_positions':compare(entry,read(final/'render/GeneratedScreen.json')),
         'final_folder':str(final),'visual_acceptance':None,'old_artifacts_unchanged':True})
    print('offline composition complete',final,'geometry',result['geometry_check_passed'],flush=True)


if __name__=='__main__':run()
