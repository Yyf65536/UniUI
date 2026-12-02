"""Complete same-generation, within-model feedback-v6 control/ablation table.

All200 cells retained. Reuse only exact input/DSL/image evidence, not scores.
The missing orientation-off inputs are derived by equality across all40 cases.
No paid client, new generation, metric filtering or historical rewriting.
"""
from copy import deepcopy
from pathlib import Path
import fcntl
import os
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v4.contracts import check_local
from viewport_v4.compiler import compose
from viewport_v4.gates import gate
from viewport_v6.compiler import compile_rn
from .feedback_v6 import replay
from .feedback_v5 import protected
from .evaluate_artifact_isolated_v4 import evaluate

OUT = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
OLD = OUT/'fixed20-within-model-study-18-inputbinding1'
D = OUT/'paper-feedback-v6-within-model54'
MODELS = ['glm-5.3-flash', 'deepseek-v4.1-flash']
ARMS = ['full', 'direct_rn', 'minus_orientation', 'minus_feedback', 'raw']


def same_dsl(a, b):
    return all(read(Path(a)/name) == read(Path(b)/name) for name in ('local.json', 'shallow.json'))


def prepare():
    assert not D.exists()
    audit = read(OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json')
    assert len(audit['rows']) == 200
    assert all(sha(p) == h for p, h in audit['bindings'].items())
    assert all(sha(p) == h for p, h in read(OLD/'FREEZE.json').items())
    sources = read(OLD/'SOURCES.json'); pages = read(OLD/'PROTOCOL.json')['pages']
    original = {(r['model'], r['page'], r['arm']): r for r in audit['rows']}
    glm = {r['page']: r for r in read(OUT/'offline-feedback32/RESULTS.json')['rows']}
    glm_inputs = {r['page']: r for r in read(OUT/'offline-feedback28/RESULTS.json')['rows']}
    deep = {r['page']: r for r in read(OUT/'offline-feedback33-deepseek/RESULTS.json')['rows']}
    deep_metrics = {r['page']: r for r in read(OUT/'offline-feedback33-deepseek/metrics/RESULTS.json')['rows'] if r['arm'] == 'feedback_v6'}
    rows = []; missing = []; reuse = []
    for model in MODELS:
        for page in pages:
            baseline = original[model, page, 'minus_feedback'].get('render_folder')
            candidate = (glm if model == MODELS[0] else deep)[page]
            full_folder = candidate.get('candidate')
            scores = candidate.get('metrics') if model == MODELS[0] else deep_metrics[page]['metrics']
            if baseline:
                actual_base = (glm_inputs if model == MODELS[0] else deep)[page]['baseline']
                assert same_dsl(baseline, actual_base)
                assert full_folder and scores is not None
                assert protected(read(Path(full_folder)/'local.json')) == protected(read(Path(baseline)/'local.json'))
                code, _ = compile_rn(compose(read(Path(full_folder)/'shallow.json'), read(Path(full_folder)/'local.json'), sources[page]['preflight']))
                assert code == (Path(full_folder)/'GeneratedScreen.tsx').read_text()
                expected_hash = candidate['image_sha256'] if model == MODELS[0] else deep_metrics[page]['image_sha256']
                assert sha(Path(full_folder)/'render/GeneratedScreen.png') == expected_hash
            else:
                assert full_folder is None and scores is None
            for arm in ARMS:
                old = original[model, page, arm]
                row = {'model': model, 'page': page, 'arm': arm, 'render_folder': old.get('render_folder'),
                    'metrics': deepcopy(old.get('metrics')), 'generation_reused': True,
                    'original_generation_first_evaluable': old.get('first_generation_evaluable'),
                    'new_generation_success': None, 'provenance': 'frozen18 unchanged arm'}
                if arm == 'full':
                    row.update(render_folder=full_folder, metrics=scores, provenance='fixed feedback_v6 from32/33; original generation retained')
                elif arm == 'minus_orientation' and baseline:
                    raw = original[model, page, 'raw']['render_folder']
                    if same_dsl(raw, baseline):
                        row.update(render_folder=full_folder, metrics=scores, provenance='exact raw/oriented DSL equality; same deterministic feedback_v6 output reused')
                        reuse.append({'model': model, 'page': page, 'raw': raw, 'oriented': baseline})
                    else:
                        row.update(render_folder=None, metrics=None, provenance='pending fixed feedback_v6 on raw input')
                        missing.append({'model': model, 'page': page, 'input': raw})
                rows.append(row)
    assert len(rows) == 200 and len(missing) == 1 and len(reuse) == 37
    inputs = {str(p): sha(p) for p in (ROOT/'research/viewport_v8').glob('*.py')}
    files = [OLD/'FINAL_WITHIN_MODEL_AUDIT.v1.json', OLD/'SOURCES.json', OLD/'SOURCE_GOLD.json', OLD/'PROTOCOL.json', OLD/'FREEZE.json',
        OUT/'PAPER_PRIORITY_DECISION.v54.json', OUT/'offline-feedback32/RESULTS.json', OUT/'offline-feedback32/PROTOCOL.json',
        OUT/'offline-feedback32/AUDIT_REPORT.json', OUT/'offline-feedback33-deepseek/RESULTS.json',
        OUT/'offline-feedback33-deepseek/PROTOCOL.json', OUT/'offline-feedback33-deepseek/metrics/RESULTS.json',
        OUT/'offline-feedback33-deepseek/AUDIT_REPORT.json']
    for r in rows:
        if r['render_folder']:
            folder = Path(r['render_folder'])
            for name in ('local.json', 'shallow.json', 'GeneratedScreen.tsx', 'render/GeneratedScreen.json', 'render/GeneratedScreen.png'):
                p = folder/name
                if p.exists(): files.append(p)
    inputs.update({str(p): sha(p) for p in files})
    iso = OUT/'offline-divider-axis-19'; isolation = read(iso/'ISOLATION.json'); project = Path(isolation['isolated_project'])
    assert all(sha(project/p) == h for p, h in read(iso/'DEPENDENCY_PARITY.json')['files'].items())
    assert all(sha(project/p) == h for p, h in isolation['project_hashes'].items())
    D.mkdir()
    save(D/'PROTOCOL.json', {'created': now(), 'models': MODELS, 'pages': pages, 'arms': ARMS,
        'cells': 200, 'new_api_calls_cap': 0, 'new_render_cap': 6, 'missing_cases': missing,
        'source_orientation': 'unchanged frozen18 orientation', 'feedback': 'feedback_v6 fixed six stages',
        'sequence': ['margin_box', 'wrapping', 'minimum_tracks', 'source_gutters', 'blank_tracks', 'source_vertical_spacing'],
        'generation': 'exact original producer_v9 outputs retained; no new first-generation success claim',
        'scope': 'same-cohort exploratory offline method revision, not fresh formal20 or held-out confirmation',
        'selection': 'same method for all20 pages per model; no per-page score-selected candidate; exact equality reuse only',
        'all14metrics_and_failures_retained': True, 'geometry_and_source_gates_unchanged_diagnostic_not_promotion_gate': True,
        'no_composite_no_cross_model_ranking': True, 'inputs': inputs})
    save(D/'PROTOCOL_BINDING.json', {'sha256': sha(D/'PROTOCOL.json')})
    save(D/'INITIAL_ROWS.json', rows); save(D/'EXACT_INPUT_EQUIVALENCE.json', reuse)
    save(D/'PROGRESS.json', {'status': 'prepared', 'pid': None, 'new_renders': 0})
    print({'cells': len(rows), 'exact_reuse': len(reuse), 'missing': missing, 'api_cap': 0}, flush=True)


def run():
    protocol = read(D/'PROTOCOL.json')
    assert sha(D/'PROTOCOL.json') == read(D/'PROTOCOL_BINDING.json')['sha256']
    assert all(sha(p) == h for p, h in protocol['inputs'].items())
    assert read(D/'PROGRESS.json')['status'] == 'prepared'
    sources = read(OLD/'SOURCES.json'); gold = read(OLD/'SOURCE_GOLD.json')['pages']; renders = []
    with (D/'process.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        save(D/'PROGRESS.json', {'status': 'running', 'pid': os.getpid(), 'new_renders': 0})
        try:
            metric_rows = []; outputs = []
            for case in protocol['missing_cases']:
                page, model = case['page'], case['model']; entry = sources[page]
                def emit(folder, shallow, local, current_entry):
                    assert len(renders) < protocol['new_render_cap']
                    assert check_local(local, shallow, current_entry['preflight']['groups'])['valid']
                    folder.mkdir(parents=True, exist_ok=False)
                    unified = compose(shallow, local, current_entry['preflight']); code, proof = compile_rn(unified)
                    for name, value in [('local', local), ('shallow', shallow), ('unified-dsl', unified), ('COMPILE_PROOF', proof)]:
                        save(folder/(name+'.json'), value)
                    artifact = folder/'GeneratedScreen.tsx'; artifact.write_text(code)
                    review = folder/'EXECUTION_REVIEW.json'
                    save(review, {'source_sha256': sha(artifact), 'execution_review_passed': True,
                        'basis': 'Exact trusted compiler output, strict canonical DSL, feedback_v6 content/leaf/tree invariance checked'})
                    measured = evaluate(artifact, folder/'evaluation', current_entry, gold[page], review,
                        expo_dir=OUT/'offline-divider-axis-19/isolated-expo', port=8199)
                    assert measured['status'] != 'render_failed', 'PRESERVE_LOCAL_FAILURE'
                    (folder/'render').symlink_to(folder/'evaluation/render', target_is_directory=True)
                    save(folder/'STRONG_GATE.json', gate(unified, read(folder/'render/GeneratedScreen.json')))
                    renders.append(str(folder)); save(D/'PROGRESS.json', {'status': 'running', 'pid': os.getpid(), 'new_renders': len(renders)})
                dest = D/'missing'/model/('page-'+page)
                final, _ = replay(case['input'], dest, entry, emit=emit)
                assert protected(read(Path(case['input'])/'local.json')) == protected(read(final/'local.json'))
                metric_rows.append({'model': model, 'page': page, 'arm': 'minus_orientation', 'render_folder': str(final)})
                outputs.append(dict(case, output=str(final), proof=str(dest/'RESULT.json')))
            assert all(sha(p) == h for p, h in protocol['inputs'].items())
            save(D/'MISSING_OUTPUTS.json', {'rows': outputs, 'new_renders': renders, 'new_api_calls': 0})
            save(D/'METRIC_INPUTS.json', {'sources': str(OLD/'SOURCES.json'), 'rows': metric_rows})
            save(D/'PROGRESS.json', {'status': 'render_complete_metrics_pending', 'pid': None, 'new_renders': len(renders)})
            print({'missing_cases_completed': len(outputs), 'new_renders': len(renders), 'new_api_calls': 0}, flush=True)
        except Exception as exc:
            save(D/'LOCAL_STOP.json', {'error': type(exc).__name__+':'+str(exc)})
            save(D/'PROGRESS.json', {'status': 'stopped', 'pid': None, 'new_renders': len(renders)}); raise


if __name__ == '__main__':
    import sys
    {'prepare': prepare, 'run': run}[sys.argv[1]]()
