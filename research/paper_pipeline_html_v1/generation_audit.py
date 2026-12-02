"""Audit source identity, paired evidence, budgets and shared DSL compilation."""
from collections import Counter
import json
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha
from viewport_v4.compiler import compose, compile_rn
from .generation_review import RUNS


def audit(output):
    rows, budgets, requests, bindings, evidence = [], [], [], [], {}
    for variant, name in RUNS:
        root = ROOT/'outputs'/name
        protocol = read(root/'PROTOCOL.json')
        assert (root/'SUMMARY.json').exists(), 'RUN_NOT_FINISHED:'+name
        assert all(sha(f) == h for f, h in protocol['input_bindings'].items())
        bindings.append(dict(run=name, inputs_unchanged=True, count=len(protocol['input_bindings'])))
        cases = read(protocol['sources'])
        for model in protocol['models']:
            for page in protocol['pages']:
                for arm in ('direct_groups', 'raw', 'full'):
                    folder = root/model/arm/f'page-{page}'
                    result = read(folder/'RESULT.json')
                    row = dict(variant=variant, model=model, page=page, arm=arm, status=result['status'])
                    if result['status'] == 'rendered':
                        rendered = Path(result['folder'])
                        capture = read(rendered/'render/GeneratedScreen.json')
                        assert not capture['externalRequests']
                        assert capture['diagnostics']['viewport']['width'] == cases[page]['entry']['receipt']['canvas'][0]
                        assert capture['diagnostics']['viewport']['height'] == cases[page]['entry']['receipt']['canvas'][1]
                        row['network_free_capture'] = True
                        if arm != 'direct_groups':
                            dsl = read(rendered/'unified-dsl.json')
                            shallow = dict(schema='uniui-shallow-v2', background=dsl['background'], groups=[
                                dict(id=c['id'], component=c['component'], role=c['role'], layout=c['root']['kind']) for c in dsl['components']])
                            local = dict(locals=[dict(group_id=c['id'], root=c['root']) for c in dsl['components']])
                            rebuilt = compose(shallow, local, cases[page]['entry']['preflight'])
                            assert rebuilt['components'] == dsl['components'] and rebuilt['topology'] == dsl['topology']
                            code, proof = compile_rn(dsl)
                            assert 'export default function GeneratedScreen' in code
                            row.update(shared_canonical_schema_valid=True, rn_compile_only=True,
                                       rn_node_count=proof['node_count'], rn_runtime_tested=False)
                    rows.append(row)
                    if arm == 'full': continue
                    log = folder/'requests.jsonl'
                    events = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
                    starts = [e for e in events if e['event'] == 'started']
                    prior_calls = result.get('original_calls', 0)
                    if variant == 'validation_v4' and result['status'] != 'rendered':
                        prior = Path(protocol['initial_run'])/model/arm/f'page-{page}'/'requests.jsonl'
                        prior_calls = sum(json.loads(line)['event']=='started' for line in prior.read_text().splitlines())
                    assert len(starts)+prior_calls <= protocol['physical_cap_per_page'][page]
                    budgets.append(dict(variant=variant, model=model, page=page, arm=arm, new_physical_calls=len(starts),
                                        reused_initial_calls=prior_calls, per_page_cap=protocol['physical_cap_per_page'][page]))
                    for event in starts:
                        req = read(event['request_file'])
                        assert req['max_output_tokens'] == protocol['wire_max_tokens'][model]
                        assert req.get('reasoning', {'effort':req.get('reasoning_effort')}) == {'effort':'low'}
                        if model.startswith('gpt-'):
                            assert req['endpoint'].startswith('https://api.openai.com/v1')
                        for item in req['images']:
                            assert sha(item['path']) == item['sha256']
                        requests.append(dict(variant=variant, model=model, page=page, arm=arm, stage=event['stage'],
                                             request_file=event['request_file'], request_sha256=sha(event['request_file'])))
                        if variant == 'evidence_v2':
                            ledger = next(json.loads(p.split('GENERATION_LAYOUT_EVIDENCE=',1)[1]) for p in req['prompt'] if 'GENERATION_LAYOUT_EVIDENCE=' in p)
                            assert not any('SOURCE_INITIAL_WIDTH_BRACKETS=' in p for p in req['prompt'])
                            for gid, value in ledger.items():
                                assert value == dict(cases[page]['ledger'][gid], source_tracks=cases[page]['tracks'][gid])
                            key = (model, page, tuple(sorted(ledger)))
                            signature = dict(ledger=ledger, images=[i['sha256'] for i in req['images']])
                            evidence.setdefault(key, {})[arm] = signature
    pairs = []
    for key, arms in evidence.items():
        if len(arms) == 2:
            assert arms['raw'] == arms['direct_groups']
            pairs.append(dict(model=key[0], page=key[1], groups=key[2], identical_evidence=True))
    save(output/'AUDIT.json', dict(rows=rows, budgets=budgets, requests=requests, bindings=bindings,
         paired_batch_evidence=pairs, new_physical_calls=sum(b['new_physical_calls'] for b in budgets),
         paid_amount_known=False, total_cost_usd=None,
         note='Physical transport retries consume the same per-page pool; an unavailable later correction is retained as such. No best-of metric selection. RN compilation is not runtime validation.'))
    print(dict(cases=len(rows), new_physical_calls=sum(b['new_physical_calls'] for b in budgets),
               rn_compiled=sum(r.get('rn_compile_only',False) for r in rows), paired_batch_evidence=len(pairs)))


if __name__ == '__main__':
    import sys
    audit(Path(sys.argv[1]).resolve())
