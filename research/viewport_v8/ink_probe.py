"""Initial-only source typography/schema probe; no correction or score reroll."""
import fcntl, os, traceback
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v4.contracts import check_local
from viewport_v3.errors import parse_json
from viewport_v3_live.client import TerminalBatch
from viewport_v7.deepseek_client_confirmed import Client
from viewport_v6.pipeline import emit_checked
from .producer_v8 import request
from .diagnostics_v3 import validate
from .ablation_pipeline import run as pipeline
from .replay import OUT

GROUPS = ['g02', 'g03', 'g05']
CAP = 3


def paths(model):
    assert model in ('glm-5.3-flash', 'deepseek-v4.1-flash')
    return OUT / ('full-page-development-12-' + model), OUT / ('ink-stage-development-14-' + model)


def prepare(model):
    parent, n = paths(model)
    assert read(parent / 'PROGRESS.json')['status'] == 'completed_pending_review'
    assert not (parent / 'STOP.json').exists()
    n.mkdir(exist_ok=False)
    (n / 'SOURCES.json').write_bytes((parent / 'SOURCES.json').read_bytes())
    source = parent / 'page-177/first-renderable'
    for name in ('shallow.json', 'local.json'):
        (n / name).write_bytes((source / name).read_bytes())
    files = list((ROOT / 'research').glob('viewport_v*/*.py'))
    files += [n / name for name in ('SOURCES.json', 'shallow.json', 'local.json')]
    files += [source / name for name in ('shallow.json', 'local.json', 'STRONG_GATE.json')]
    files += [ROOT / 'src/uniui/llm.py', ROOT / 'scripts/local_pilot.py', OUT / 'SOURCE_GOLD.v2.json']
    entry = read(n / 'SOURCES.json')['177']
    files += [Path(entry['receipt']['reference']), Path(entry['review']['ocr_path'])]
    files += [parent / 'page-177/crops' / (gid + '.png') for gid in GROUPS]
    save(n / 'FREEZE.json', {str(p): sha(p) for p in files})
    save(n / 'PROTOCOL.json', {
        'created': now(), 'model': model, 'parent': str(parent), 'page': '177', 'groups': GROUPS,
        'scope': 'one initial local batch per model; fixed three known development groups; not a whole-page first pass',
        'physical_cap': CAP, 'combined_two_model_cap': 6, 'planned_initial_requests': 1,
        'structural_corrections': 0, 'max_output_tokens': 16384, 'sdk_retries': 0,
        'length_retry': False, 'geometry_paid_retry': False, 'score_reroll': False,
        'connection_attempts_including_history': 3, 'backoff_seconds': [5, 15],
        'other_provider_errors': 'stop and preserve; no permission/refusal/balance bypass',
        'producer': 'producer_v8; source-constrained schema and source raster ink/color evidence',
        'validator': 'unchanged diagnostics_v3 canonical/source checks',
        'typography': 'fresh initial inference from source only; no post-hoc changes to accepted fonts',
        'scope_of_composition': 'same-model diagnostic hybrid: all other groups exactly from development12 first-renderable',
        'no_new_whole_page_success_credit': True, 'all_historical_outputs_unchanged': True,
        'freeze_sha256': sha(n / 'FREEZE.json')})
    save(n / 'PROGRESS.json', {'status': 'prepared', 'pid': None})


def run(model):
    parent, n = paths(model)
    with (n / 'process.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        freeze = read(n / 'FREEZE.json')
        assert all(sha(p) == h for p, h in freeze.items())
        progress = read(n / 'PROGRESS.json'); assert progress['status'] == 'prepared'
        progress.update(status='running', pid=os.getpid()); save(n / 'PROGRESS.json', progress)
        client = None
        try:
            entry = read(n / 'SOURCES.json')['177']
            groups = [g for g in entry['preflight']['groups'] if g['id'] in GROUPS]
            sh = read(n / 'shallow.json')
            sub = dict(sh, groups=[g for g in sh['groups'] if g['id'] in GROUPS])
            images = [('canonical application viewport', Path(entry['receipt']['reference']))]
            images += [(gid + ' canonical crop', parent / 'page-177/crops' / (gid + '.png')) for gid in GROUPS]
            body, bindings = request(model, 'local', entry, groups, images, sub)
            client = Client(n, model, cap=CAP)
            text, _ = client.call('p177-ink-local1-v1', body, bindings)
            (n / 'v1.txt').write_text(text)
            value, errors = parse_json(text, 'local')
            diagnostic = {'pipeline_valid': False, 'raw_wire_valid': False, 'issues': errors}
            if not errors:
                diagnostic = validate(value, groups, sub, entry)
            save(n / 'DIAGNOSTICS.json', diagnostic)
            result = {'page': '177', 'groups': GROUPS, 'raw_wire_valid': diagnostic['raw_wire_valid'],
                      'pipeline_valid': diagnostic['pipeline_valid'], 'whole_page_first_generation': False,
                      'structural_corrections': 0, 'layout_success': False, 'scores': None}
            if diagnostic['pipeline_valid']:
                old = read(n / 'local.json')
                updated = {g['group_id']: g for g in diagnostic['canonical']['locals']}
                hybrid = {'locals': [updated.get(g['group_id'], g) for g in old['locals']]}
                assert {g['group_id'] for g in old['locals']} == {g['group_id'] for g in hybrid['locals']}
                for a, b in zip(old['locals'], hybrid['locals']):
                    if a['group_id'] not in GROUPS:
                        assert a == b
                canonical = check_local(hybrid, sh, entry['preflight']['groups'])
                assert canonical['valid'], canonical['issues']
                first = n / 'hybrid-first-renderable'
                initial = emit_checked(first, sh, hybrid, entry['preflight'])
                rows = pipeline(first, n / 'unified-feedback', entry, arms=('full',))
                final = Path(rows[0]['final_folder'])
                result.update(first_folder=str(first), final_folder=str(final),
                              hybrid_initial_geometry=initial, hybrid_final_geometry=read(final / 'STRONG_GATE.json'),
                              unchanged_other_group_count=len(old['locals'])-len(GROUPS),
                              hybrid_not_formal_sample=True)
            save(n / 'RESULT.json', result)
            progress.update(status='completed_pending_review', pipeline_valid=diagnostic['pipeline_valid'])
        except TerminalBatch as error:
            progress.update(status='terminal_page_failure', error=str(error), scores=None)
            save(n / 'RESULT.json', progress)
        except Exception as error:
            progress.update(status='stopped', error=type(error).__name__ + ':' + str(error))
            save(n / 'LOCAL_STOP.json', {'error': progress['error'], 'traceback': traceback.format_exc()})
            raise
        finally:
            if client:
                client.close()
            progress['pid'] = None
            save(n / 'PROGRESS.json', progress)
        assert all(sha(p) == h for p, h in freeze.items())
        print(model, progress, flush=True)


if __name__ == '__main__':
    import sys
    action, model = sys.argv[1:]
    {'prepare': prepare, 'run': run}[action](model)
