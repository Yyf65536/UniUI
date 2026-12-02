"""Initial-only direct RN readiness generation; does not execute generated code."""
import fcntl, os, traceback
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v3.errors import parse_json
from viewport_v3_live.client import TerminalBatch
from .transport_v2 import Client
from .direct_rn_v2 import request
from .replay import OUT


def directory(model):
    assert model in ('glm-5.3-flash', 'deepseek-v4.1-flash')
    return OUT / ('direct-rn-development-16-' + model)


def prepare(model):
    n = directory(model); n.mkdir(exist_ok=False)
    entry = read(OUT / 'SOURCES.revision3.json')['177']; save(n / 'SOURCES.json', {'177': entry})
    body, bindings = request(model, entry, n / 'crops')
    # Store the exact request without credentials. Images are bound by file hash.
    save(n / 'BODY.json', body); save(n / 'IMAGES.json', bindings)
    paths = list((ROOT / 'research').glob('viewport_v*/*.py'))
    paths += list((ROOT / 'research/viewport_v8').glob('*.cjs'))
    paths += list((ROOT / 'renderers').glob('*diagnostics*.js'))
    paths += [n / name for name in ('SOURCES.json', 'BODY.json', 'IMAGES.json')]
    paths += [OUT / 'SOURCE_GOLD.v2.json', ROOT / 'src/uniui/llm.py', ROOT / 'scripts/local_pilot.py']
    paths += [Path(x['path']) for x in bindings]
    save(n / 'FREEZE.json', {str(p): sha(p) for p in paths})
    save(n / 'PROTOCOL.json', {'created': now(), 'model': model, 'pages': ['177'],
        'purpose': 'initial-only actual direct RN readiness; not formal20 or isolated DSL causal estimate',
        'physical_cap': 3, 'combined_full_and_direct_two_model_cap': 22,
        'planned_initial_requests': 1, 'structural_corrections': 0, 'sdk_retries': 0, 'max_output_tokens': 16384,
        'connection_attempts_max_including_history': 3, 'backoff_seconds': [5, 15], 'length_retry': False,
        'other_provider_error': 'stop and preserve; no refusal/permission/balance bypass',
        'producer': 'direct_rn_v2', 'shared_source_evidence': 'source3 canonical screenshot, all crops, local coordinates/OCR/palette/raster ink/color',
        'generated_output': 'direct TSX in JSON transport, no generated DSL',
        'execution': 'generation only; saved code inspected before common contract/typecheck/DOM evaluation',
        'source_gates_unchanged': True, 'all_available_renders_evaluated_regardless_of_layout_pass': True,
        'no_geometry_retry_or_score_selection': True, 'freeze_sha256': sha(n / 'FREEZE.json')})
    save(n / 'PROGRESS.json', {'status': 'prepared', 'pid': None})


def run(model):
    n = directory(model)
    with (n / 'process.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        freeze = read(n / 'FREEZE.json'); assert all(sha(p) == h for p, h in freeze.items())
        state = read(n / 'PROGRESS.json'); assert state['status'] == 'prepared'
        state.update(status='running', pid=os.getpid()); save(n / 'PROGRESS.json', state)
        client = None
        try:
            client = Client(n, model, cap=3)
            text, _ = client.call('p177-direct-v1', read(n / 'BODY.json'), read(n / 'IMAGES.json'))
            (n / 'v1.txt').write_text(text)
            value, errors = parse_json(text, 'direct_rn')
            valid = not errors and isinstance(value, dict) and set(value) == {'tsx'} and isinstance(value['tsx'], str) and bool(value['tsx'].strip())
            if valid:
                (n / 'GeneratedScreen.tsx').write_text(value['tsx'])
            result = {'page': '177', 'model': model, 'wrapper_valid': valid, 'parse_errors': errors,
                      'generated_DSL': False, 'code_executed': False, 'metrics': None,
                      'status': 'code_saved_pending_contract_review' if valid else 'code_wrapper_rejected'}
            save(n / 'RESULT.json', result); state['status'] = result['status']
        except TerminalBatch as error:
            state.update(status='terminal_generation_failure', error=str(error)); save(n / 'RESULT.json', dict(state, metrics=None))
        except Exception as error:
            state.update(status='stopped', error=type(error).__name__+':'+str(error))
            save(n / 'LOCAL_STOP.json', {'error': state['error'], 'traceback': traceback.format_exc()}); raise
        finally:
            if client: client.close()
            state['pid'] = None; save(n / 'PROGRESS.json', state)
        assert all(sha(p) == h for p, h in freeze.items())
        print(model, state['status'], flush=True)


if __name__ == '__main__':
    import sys
    action, model = sys.argv[1:]
    {'prepare': prepare, 'run': run}[action](model)
