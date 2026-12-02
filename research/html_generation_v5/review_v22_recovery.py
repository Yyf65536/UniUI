"""V22 offline recovery: compare decoded table values to frozen source evidence, not column ordering."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha
from paper_pipeline_html_v1.generation_summary import compare
from .method import enable_typography
from .runner import ARMS
from .evidence_tables_v22 import encode, unpack


def collect(run, output, label):
    output.mkdir(exist_ok=True)
    protocol=read(run/'PROTOCOL.json');cases=read(protocol['sources'])
    sources={p:c['entry'] for p,c in cases.items()}
    source_file=output/'SOURCES.json'
    if source_file.exists():assert read(source_file)==sources
    else:save(source_file,sources)
    cache_import=output/'METRIC_CACHE_IMPORT.json'
    if cache_import.exists():
        cache=read(cache_import)
        assert sha(cache['source_mapping'])==cache['source_mapping_sha256']
        assert read(cache['source_mapping'])==sources,'METRIC_CACHE_SOURCE_CHANGED'
        for item in cache['imports']:
            assert sha(item['source'])==sha(item['destination'])==item['sha256']
    done={}
    for batch in output.glob('*/RESULTS.json'):
        for row in read(batch)['rows']:
            if row.get('metrics'):
                done[(row['page'],row['image_sha256'])]=(row,str(batch))
    fresh=[];aliases=[];pending=[];seen={}
    for model in protocol['models']:
        for page in protocol['pages']:
            for arm in ARMS:
                file=run/model/arm/f'page-{page}'/'RESULT.json'
                key=[model,page,arm]
                if not file.exists():pending.append(key);continue
                result=read(file)
                row=dict(model=model,page=page,arm=arm,render_status=result['status'],
                         render_folder=result.get('folder') if result['status']=='rendered' else None,
                         previous_ssim=result.get('ssim'),result_file=str(file),result_sha256=sha(file))
                if row['render_folder']:
                    digest=sha(Path(row['render_folder'])/'render/GeneratedScreen.png');cachekey=(page,digest)
                    if cachekey in done:
                        old,witness=done[cachekey]
                        aliases.append(dict(row=dict(deepcopy(old),**row),witness=witness,witness_sha256=sha(witness)))
                        continue
                    if cachekey in seen:
                        aliases.append(dict(row=row,batch_key=seen[cachekey],image_sha256=digest));continue
                    seen[cachekey]=key
                fresh.append(row)
    save(output/(label+'_INPUT.json'),dict(rows=fresh,sources=str(source_file)))
    save(output/(label+'_ALIASES.json'),aliases)
    save(output/(label+'_PENDING.json'),pending)
    print(dict(fresh=len(fresh),reused=len(aliases),not_run=len(pending)))


def summarize(run,output,label):
    protocol=read(run/'PROTOCOL.json');cohort=read(protocol['cohort'])
    rows=read(output/label/'RESULTS.json')['rows'];table={(r['model'],r['page'],r['arm']):r for r in rows}
    for alias in read(output/(label+'_ALIASES.json')):
        row=alias['row']
        if 'batch_key' in alias:
            donor=table[tuple(alias['batch_key'])]
            assert donor['image_sha256']==alias['image_sha256']
            row=dict(deepcopy(donor),**row)
        else:assert sha(alias['witness'])==alias['witness_sha256']
        rows.append(row)
    assert len(rows)==len({(r['model'],r['page'],r['arm']) for r in rows})
    summaries={}
    for model in protocol['models']:
        summaries[model]={}
        for split,pages in [('all20',cohort['pages']),('development10',cohort['original10']),('extension10',cohort['extension10'])]:
            arms={a:{r['page']:r for r in rows if r['model']==model and r['arm']==a and r['page'] in pages} for a in ARMS}
            coverage={a:dict(planned=len(pages),observed=len(rs),statuses=dict(Counter(r['render_status'] for r in rs.values())),
                             completed_render_fraction=sum(r['render_status']=='rendered' for r in rs.values())/len(pages)) for a,rs in arms.items()}
            summaries[model][split]=dict(coverage=coverage,
                full_vs_direct=compare(arms['full'],arms['direct_groups']),
                generated_vs_direct=compare(arms['generated'],arms['direct_groups']),
                raw_vs_direct_initial=compare(arms['raw'],arms['direct_initial']),
                model_correction=compare(arms['generated'],arms['raw']),
                fixed_feedback=compare(arms['full'],arms['generated']))
    report=dict(run=str(run),protocol_sha256=sha(run/'PROTOCOL.json'),models=summaries,rows=rows,
        pending=read(output/(label+'_PENDING.json')),
        cohort_use=protocol.get('cohort_use','Original10 development; v11 method frozen before extension local calls.'),
        interpretation='Fixed source-compatible20: all20 are now development/regression with the old split retained for provenance. Report each model and split separately; no metric-based page/output selection. Direct is shared-perception per-group HTML, not a whole-page single-call baseline. Equal per-group logical slots and transient retry ceilings, not equal realized token usage. Generated includes model-mediated preview correction; raw does not. Full adds the fixed feedback pipeline. RN compilation is not native rendering.')
    save(output/(label+'_SUMMARY.json'),report)
    for model,splits in summaries.items():
        for split,data in splits.items():
            print(model,split,data['full_vs_direct'].get('ssim_gray_fullframe_v1'))


def audit(run,output,label):
    expected_path=output/'EVIDENCE_RECOVERY_EXPECTED.json'
    expected_source=read(expected_path)['evidence']
    assert all(sha(f)==h for f,h in read(expected_path)['bindings'].items())
    protocol=read(run/'PROTOCOL.json');cases=read(protocol['sources'])
    from .method_v22 import enable_typography as setup
    from viewport_v4.compiler import compose
    from .compiler_native_v2 import compile_rn
    setup()
    assert all(sha(f)==h for f,h in protocol['input_bindings'].items())
    inherited_imports=[]
    for import_file in sorted(run.glob('DIRECT_IMPORT_*.json')):
        imported=read(import_file)
        assert imported['new_paid_calls']==0 and imported['identical_initial_requests_verified']
        assert all(sha(f)==h for f,h in imported['input_bindings'].items())
        inherited_imports.append(dict(file=str(import_file),sha256=sha(import_file),pages=imported['pages']))
    first_import=run/'INITIAL_IMPORT.json'
    if first_import.exists():
        imported=read(first_import)
        assert imported['new_paid_calls']==0 and imported['initial_builder_unchanged']
        assert all(sha(f)==h for f,h in imported['input_bindings'].items())
        inherited_imports.append(dict(file=str(first_import),sha256=sha(first_import),pages=imported['pages'],
                                     scope='initial_and_structural_requests_only'))
    if protocol.get('visual_request_cache'):
        cache_protocol=Path(protocol['visual_request_cache'])/'PROTOCOL.json'
        assert sha(cache_protocol)==protocol['visual_cache_protocol_sha256']
    for import_file in sorted(run.glob('*/groups/*/*/*/VISUAL_IMPORT.json')):
        imported=read(import_file)
        assert imported['new_paid_calls']==0
        assert all(sha(f)==h for f,h in imported['input_bindings'].items())
        fingerprint=read(import_file.parent/(imported['stage']+'.FINGERPRINT.json'))['sha256']
        assert fingerprint==imported['identical_body_fingerprint']
        inherited_imports.append(dict(file=str(import_file),sha256=sha(import_file),
            request_id=imported['request_id'],scope='identical_visual_request_with_preview_bytes'))
    rows=[];counts=[];pairs=[];requests=[];inflight=[];tokens=Counter()
    request_ids=set();terminal_counts=Counter();normalized=[];failed_usage=[]
    for model in protocol['models']:
        for page,case in cases.items():
            for group in case['entry']['preflight']['groups']:
                signatures={}
                for arm in ('dsl','html'):
                    folder=run/model/'groups'/page/arm/group['id'];log=folder/'requests.jsonl'
                    events=[json.loads(s) for s in log.read_text().splitlines()] if log.exists() else []
                    starts=[e for e in events if e['event']=='started'];closed={e['request_id'] for e in events if e['event'] in ('completed','failed')}
                    assert len(starts)<=protocol['group_physical_cap']
                    counts.append(dict(model=model,page=page,group=group['id'],arm=arm,physical_calls=len(starts)))
                    inflight.extend(e['request_id'] for e in starts if e['request_id'] not in closed)
                    for e in starts:
                        assert e['request_id'] not in request_ids,'DUPLICATE_PHYSICAL_REQUEST_ID'
                        request_ids.add(e['request_id'])
                        req=read(e['request_file']);assert req['max_output_tokens']==protocol['wire_max_tokens'][model]
                        if model.startswith('gpt-'):assert req['endpoint']=='https://api.openai.com/v1/responses'
                        assert req.get('reasoning',{'effort':req.get('reasoning_effort')})=={'effort':'low'}
                        assert all(sha(i['path'])==i['sha256'] for i in req['images'])
                        requests.append(dict(model=model,page=page,arm=arm,stage=e['stage'],file=e['request_file'],sha256=sha(e['request_file']),
                                             request_id=e['request_id'],inherited=not Path(e['request_file']).is_relative_to(run)))
                        if e['stage'].endswith('-v1'):
                            shared=next(json.loads(p.split('SHARED_SOURCE_EVIDENCE=',1)[1]) for p in req['prompt'] if 'SHARED_SOURCE_EVIDENCE=' in p)
                            assert unpack(shared)==expected_source[page][group['id']],'SOURCE_EVIDENCE_VALUE_MISMATCH'
                            signature=dict(shared=shared,images=[i['sha256'] for i in req['images']])
                            if arm in signatures:assert signatures[arm]==signature
                            signatures[arm]=signature
                    for e in events:
                        if e['event'] in ('completed','failed'):
                            terminal_counts[(model,arm,e['event'])]+=1
                        if e['event']=='failed':
                            error=read(e['error_file'])
                            failed_usage.append(dict(model=model,page=page,arm=arm,group=group['id'],
                                request_id=e['request_id'],error_file=e['error_file'],error_sha256=sha(e['error_file']),
                                usage=error.get('usage'),billed_cost_usd=error.get('amount_usd'),
                                retryable=e.get('retryable'),provider_outcome=error.get('provider_outcome')))
                        if e['event']=='completed':
                            usage=e.get('usage') or {}
                            for key in ('input_tokens','output_tokens','prompt_tokens','completion_tokens','total_tokens'):
                                if isinstance(usage.get(key),int):tokens[(model,arm,key)]+=usage[key]
                    for validation_file in sorted(folder.glob('*VALIDATION.json')):
                        report=read(validation_file)
                        if report.get('transport_normalization'):
                            normalized.append(dict(model=model,page=page,group=group['id'],arm=arm,
                                validation=str(validation_file),sha256=sha(validation_file),accepted=report['valid'],
                                wire_changed=True,semantic_payload_rewritten=report['semantic_payload_rewritten'],
                                strict_wire_valid_before_normalization=report.get('strict_wire_valid_before_normalization'),
                                changes=report['transport_normalization']))
                if len(signatures)==2:
                    assert signatures['dsl']==signatures['html']
                    pairs.append(dict(model=model,page=page,group=group['id'],identical_initial_evidence=True))
            for arm in ARMS:
                file=run/model/arm/f'page-{page}'/'RESULT.json'
                if not file.exists():continue
                result=read(file);row=dict(model=model,page=page,arm=arm,status=result['status'])
                if result['status']=='rendered':
                    folder=Path(result['folder']);capture=read(folder/'render/GeneratedScreen.json')
                    assert not capture['externalRequests']
                    assert [capture['diagnostics']['viewport'][k] for k in ('width','height')]==case['entry']['receipt']['canvas']
                    if arm in ('raw','generated','full'):
                        dsl=read(folder/'unified-dsl.json')
                        shallow=dict(schema='uniui-shallow-v2',background=dsl['background'],groups=[dict(id=c['id'],component=c['component'],role=c['role'],layout=c['root']['kind']) for c in dsl['components']])
                        local=dict(locals=[dict(group_id=c['id'],root=c['root']) for c in dsl['components']])
                        rebuilt=compose(shallow,local,case['entry']['preflight'])
                        assert rebuilt['components']==dsl['components'] and rebuilt['topology']==dsl['topology']
                        code,proof=compile_rn(dsl);assert 'export default function GeneratedScreen' in code
                        row.update(rn_compile_pass=True,rn_node_count=proof['node_count'],rn_runtime_tested=False)
                rows.append(row)
    source_root=Path(protocol['sources']).parent.parent
    while (source_root/'READY.json').exists() and read(source_root/'READY.json').get('previous'):
        source_root=Path(read(source_root/'READY.json')['previous'])
    prep_events=[json.loads(s) for f in source_root.glob('shared-shallow/*/requests.jsonl') for s in f.read_text().splitlines()]
    save(output/(label+'_AUDIT.json'),dict(rows=rows,group_counts=counts,requests=requests,paired_evidence=pairs,
         # Keep the legacy aggregate key for earlier review readers; imported
         # requests consume the same cap but are not new charges in this run.
         new_local_physical_calls=sum(c['physical_calls'] for c in counts),
         physical_calls_in_run=len(request_ids),new_physical_calls=sum(not r['inherited'] for r in requests),
         inherited_physical_calls=sum(r['inherited'] for r in requests),
         call_accounting='physical_calls_in_run includes inherited completed/failed requests exactly once; new_physical_calls excludes them. Do not add the archived parent run again.',
         terminal_events=[dict(model=m,arm=a,event=e,count=n) for (m,a,e),n in terminal_counts.items()],
         transport_normalization=normalized,
         failed_attempt_usage=failed_usage,
         usage_scope='usage totals below cover completed calls; failed_attempt_usage separately preserves known failed-call tokens and unknown charges. Do not add token aliases together.',
         direct_imports_verified=inherited_imports,
         shared_shallow_calls=sum(e['event']=='started' for e in prep_events),shared_shallow_run=str(source_root),
         inflight=inflight,usage=[dict(model=m,arm=a,field=k,value=v) for (m,a,k),v in tokens.items()],cost_usd=None,
         all_input_bindings_unchanged=True,unknown_paid_cost_not_estimated=True))
    print(dict(local_calls=sum(c['physical_calls'] for c in counts),evidence_pairs=len(pairs),inflight=len(inflight),renders=len(rows)))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('operation',choices=['collect','summarize','audit']);p.add_argument('run',type=Path);p.add_argument('output',type=Path);p.add_argument('label')
    a=p.parse_args();globals()[a.operation](a.run.resolve(),a.output.resolve(),a.label)
