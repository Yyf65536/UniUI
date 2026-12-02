"""Full saved-cohort ancestry audit and unsent producer15 transport checks."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import json
from viewport_v4.common import ROOT, read, save, sha, now
from .interactive_ownership_v1 import diagnose
from .owned_root_diagnostics_v2 import validate as old_validate
from .owned_root_diagnostics_v3 import validate as new_validate
from .producer_v14 import request as old_request
from .producer_v15 import request as new_request, GUIDE

OUT = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD = OUT/'fixed20-within-model-study-18-inputbinding1'
NEW = OUT/'openai-source-brackets-probe51'
CACHE = OUT/'offline-source-brackets50-local-recovery1'
D = OUT/'offline-interaction-ownership53'


def run():
    histories = [OLD/'FREEZE.json', OUT/'openai-unified-probe37/FREEZE.json',
        OUT/'openai-source-advance-probe44/FREEZE.json', NEW/'FREEZE.json', NEW/'CLOSURE_HASHES.json',
        OUT/'offline-labeltracks52/FREEZE.json', CACHE/'FREEZE.json',
        ROOT/'outputs/uniform-viewport20-3model-20261103/UPSTREAM_FREEZE.json']
    historical_counts = {}
    for f in histories:
        b = read(f); b = b.get('bindings', b)
        assert all(sha(p) == h for p, h in b.items())
        historical_counts[str(f)] = len(b)
    sources = read(OLD/'SOURCES.json')
    rows = [r for r in read(OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json')['rows'] if r['arm'] in ('raw', 'full')]
    rows = [{k: r.get(k) for k in ('model', 'page', 'arm', 'render_folder')} for r in rows]
    for run in ('openai-unified-probe37', 'openai-source-advance-probe44', 'openai-source-brackets-probe51'):
        assert read(OUT/run/'PROGRESS.json')['pid'] is None
        rows += [{'model': 'gpt-5.6-terra', 'page': p, 'arm': run,
                  'render_folder': r.get('render_folder')} for p, r in read(OUT/run/'PROGRESS.json')['pages'].items()]
    assert len(rows) == 86
    inputs = {str(p): sha(p) for p in (ROOT/'research/viewport_v8').glob('*.py')}
    for p in [OLD/'SOURCES.json', OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json', *histories]:
        inputs[str(p)] = sha(p)
    for row in rows:
        if row['render_folder']:
            for name in ['local.json', 'shallow.json', 'render/GeneratedScreen.json']:
                p = Path(row['render_folder'])/name; inputs[str(p)] = sha(p)
    for p in CACHE.glob('*.json'): inputs[str(p)] = sha(p)
    for p in NEW.glob('page-*/local-*/v1.txt'): inputs[str(p)] = sha(p)
    D.mkdir(exist_ok=False)
    save(D/'PROTOCOL.json', {'created': now(), 'cells': 86, 'cohort': list(sources),
        'new_api_calls': 0, 'new_renders': 0, 'inputs': inputs,
        'prospective_change': 'Producer15 explicitly disallows nested action surfaces; validator3 detects exact parent path, stage8 shares original single correction budget.',
        'historical_acceptance_unchanged': True, 'new_model_effectiveness_unverified': True})
    results = []
    for row in rows:
        if not row['render_folder']:
            results.append(dict(row, status='unavailable_no_render', diagnostic=None)); continue
        base = Path(row['render_folder']); local = read(base/'local.json'); original = deepcopy(local)
        report = diagnose(local); assert local == original
        capture = read(base/'render/GeneratedScreen.json')
        dom = {r['id']: r for r in capture['diagnostics'].get('sourceControls', [])}
        geometry = {r['id']: r for r in capture['diagnostics']['dslGeometry']}
        # Geometry always exists, even old captures without sourceControls.
        parity = []
        for surface in report['nested_surfaces']:
            ident = surface['child']['id']; assert ident in geometry
            for owner in surface['ancestors']:
                assert owner['id'] in geometry
            if ident in dom:
                expected = {a['id'] for a in surface['ancestors']}
                assert expected <= set(dom[ident]['ancestors'])
                parity.append({'child': ident, 'ancestors_verified': sorted(expected)})
        for label in report['multiply_owned_labels']:
            if label['node'] in dom:
                assert {o['id'] for o in label['owners']} <= set(dom[label['node']]['ancestors'])
        results.append(dict(row, status='diagnosed', diagnostic=report, dom_ancestry_checks=parity,
                            source_controls_available=bool(dom)))
    stages = []
    for page in ('373', '21'):
        entry = sources[page]; groups = entry['preflight']['groups']; shallow = read(NEW/('page-'+page)/'shallow.json')
        for raw in sorted((NEW/('page-'+page)).glob('local-*/v1.txt')):
            value = json.loads(raw.read_text()); ids = set(value['groups'])
            chunk = [g for g in groups if g['id'] in ids]
            sub = dict(shallow, groups=[g for g in shallow['groups'] if g['id'] in ids])
            old, new = old_validate(value, chunk, sub, entry), new_validate(value, chunk, sub, entry)
            assert old['pipeline_valid'] and old['canonical'] == new['canonical']
            stages.append({'page': page, 'stage': raw.parent.name, 'raw_sha256': sha(raw),
                           'old_pipeline_valid': True, 'prospective_pipeline_valid': new['pipeline_valid'],
                           'issues': new['issues']})
    requests = []
    for page, entry in sources.items():
        chunk = entry['preflight']['groups'][:3]
        shallow = {'schema': 'uniui-shallow-v2', 'background': {'color': '#ffffff'}, 'groups': [
            {'id': g['id'], 'component': 'G'+g['id'][1:]+'Probe', 'role': g['name'], 'layout': 'column'} for g in chunk]}
        for model in ('glm-5.3-flash', 'deepseek-v4.1-flash', 'gpt-5.6-terra'):
            kwargs = {'source_advances': read(CACHE/(page+'.json'))}
            images = [('canonical application viewport', Path(entry['receipt']['reference']))]
            old, old_bindings = old_request(model, 'local', entry, chunk, images, shallow, **kwargs)
            new, new_bindings = new_request(model, 'local', entry, chunk, images, shallow, **kwargs)
            removed = new['input'][0]['content'].pop()
            assert removed == {'type': 'input_text', 'text': GUIDE}
            assert old == new and old_bindings == new_bindings
            requests.append({'page': page, 'model': model, 'only_ownership_instruction_added': True, 'request_sent': False})
    summary = {}
    for row in results:
        key = row['model']+'/'+row['arm']; s = summary.setdefault(key, Counter())
        s['planned'] += 1
        if row['diagnostic'] is None: s['unavailable'] += 1; continue
        diag = row['diagnostic']; s['evaluable_saved'] += 1
        s['cells_with_nested_actions'] += bool(diag['nested_surfaces'])
        s['nested_surfaces'] += len(diag['nested_surfaces'])
        s['multiply_owned_labels'] += len(diag['multiply_owned_labels'])
    assert len(stages) == 7 and len(requests) == 60
    assert all(sha(p) == h for p, h in inputs.items())
    save(D/'RESULTS.json', {'created': now(), 'rows': results, 'summary': summary,
        'saved51_local_stages': stages, 'unsent_transport_checks': requests,
        'historical_hash_counts': historical_counts, 'new_api_calls': 0, 'new_renders': 0,
        'canonical_model_outputs_not_mutated': True, 'not_new_success_rate': True})
    print(json.dumps(summary, ensure_ascii=False)); print({'old51_local_accepted': 7,
        'prospective_local_rejected': sum(not r['prospective_pipeline_valid'] for r in stages), 'unsent_checks': len(requests)})


if __name__ == '__main__':
    run()
