"""Read-only recomputation of outcomes; separate artifacts and old scores."""
from pathlib import Path
from collections import Counter
from viewport_v4.compiler import compose,compile_rn
from viewport_v4.gates import gate
from viewport_v5.run import check as historical_check
from viewport_v5.alignment import compare
from .offline import OUT,OLD,read,save,sha,now,invariant
from .diagnostics import save_explanation

def run():
    dest=OUT/'glm-probe-1';progress=read(dest/'PROGRESS.json')
    assert progress['status'] in ('completed','stopped') and progress['pid'] is None
    historical_check()
    preserved=read(OUT/'PRESERVED_BEFORE.json')
    for p,d in preserved.items():assert sha(p)==d,p
    for p,d in read(dest/'PROTOCOL.json')['implementation_bindings'].items():assert sha(p)==d,p
    recovery=OUT/'detached-completion-1'
    ledger_dest=dest
    if (recovery/'PROGRESS.json').exists():
        rp=read(recovery/'PROGRESS.json');assert rp['status'] in ('completed','stopped') and rp['pid'] is None
        for p,d in read(recovery/'PROTOCOL.json')['implementation_bindings'].items():assert sha(p)==d,p
        assert (recovery/'requests.jsonl').read_bytes().startswith((dest/'requests.jsonl').read_bytes())
        ledger_dest=recovery
    events=[__import__('json').loads(x) for x in (ledger_dest/'requests.jsonl').read_text().splitlines()]
    starts=[e for e in events if e['event']=='started'];ends=[e for e in events if e['event'] in ('completed','failed')]
    assert len(starts)<=32 and len({e['request_id'] for e in starts})==len(starts)
    assert Counter(e['request_id'] for e in starts)==Counter(e['request_id'] for e in ends)
    for e in ends:
        if e['event']=='completed':assert e['response_model']=='glm-5.3-flash'
    rows=[];sources=read(OLD/'SOURCES.json')
    records=[('saved_output_offline',r) for r in read(OUT/'OFFLINE_SUMMARY.json')['rows']]
    records += [('fresh_glm_local',progress['pages'].get(p,{'page':p,'status':'not_run'})) for p in ['159','129','2','177']]
    if (OUT/'tracks-offline-1/RESULT.json').exists():records.append(('row_track_recovery',read(OUT/'tracks-offline-1/RESULT.json')))
    if (OUT/'flex-zero-offline-1/RESULT.json').exists():records.append(('backend_flex_zero_recovery',read(OUT/'flex-zero-offline-1/RESULT.json')))
    if (recovery/'RESULT.json').exists():records.append(('detached_tree_recovery',read(recovery/'RESULT.json')))
    for phase,r in records:
        row={'page':r['page'],'phase':phase,'status':r['status'],'original_scores_replaced':False}
        if 'final_folder' in r:
            f=Path(r['final_folder']);sh=read(f/'shallow.json');local=read(f/'local.json');entry=sources[r['page']]
            u=compose(sh,local,entry['preflight']);assert u==read(f/'unified-dsl.json')
            compiler=compile_rn
            if r.get('compiler')=='viewport_v6.compiler':
                from .compiler import compile_rn as compiler
            code,proof=compiler(u);assert code==(f/'GeneratedScreen.tsx').read_text();assert proof==read(f/'COMPILE_PROOF.json')
            rd=read(f/'render/GeneratedScreen.json');assert rd['typechecked'] and not rd['pageErrors']
            assert rd['renderer']=='react-native-expo-web'
            g=gate(u,rd);assert g==read(f/'STRONG_GATE.json');assert g['geometry_check_passed']==(r['status']=='geometry_passed')
            save_explanation(f,entry)
            row.update(final_folder=str(f),typechecked=True,issue_count=len(g['issues']),issues=g['issues'],alignment=compare(entry,rd))
        else:row.update(error=r.get('error'),issue_count=None)
        rows.append(row)
    final_pages={r['page']:r for r in rows if r['phase']!='saved_output_offline'}
    audit={'created_utc':now(),'rows':rows,'offline_successes':sum(r['status']=='geometry_passed' for r in rows if r['phase']=='saved_output_offline'),
        'fresh_local_successes':sum(r['status']=='geometry_passed' for r in rows if r['phase']=='fresh_glm_local'),
        'final_four_pages_successes':sum(r['status']=='geometry_passed' for r in final_pages.values()),
        'fresh_local_denominator':4,'ledger':dict(Counter(e['event'] for e in events)),'inflight':0,
        'response_models':dict(Counter(e.get('response_model') for e in ends)),'historical_chain_verified':True,'immediate_history_files_unchanged':len(preserved),
        'new_openai_calls':0,'new_deepseek_calls':0,'new_14_metrics':False,
        'limits':['development evidence on six previously used pages, not an independent evaluation',
        'two saved-output spacing repairs are not fresh model generation successes',
        'node/glyph bounds do not certify layout similarity or complete source text recognition',
        'zero-spacing repairs may be visually cramped; source-match diagnostics are descriptive, never selection criteria',
        'no guarantee for arbitrary models or unseen screenshots; native device rendering untested']}
    save(OUT/'FINAL_AUDIT.json',audit)
    save(OUT/'ACTIVE_HANDOFF.json',{'status':'audited' if progress['status']=='completed' else 'stopped_audited','pid':None,'audit':str(OUT/'FINAL_AUDIT.json'),
        'fresh_local_successes':audit['fresh_local_successes'],'final_four_pages_successes':audit['final_four_pages_successes'],'fresh_local_denominator':4,'offline_successes':audit['offline_successes'],'ledger':audit['ledger']})
    print({k:audit[k] for k in ['offline_successes','fresh_local_successes','final_four_pages_successes','ledger','inflight']})
if __name__=='__main__':run()
