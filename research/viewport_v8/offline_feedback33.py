"""Fixed20 saved DeepSeek outputs, prospective feedback v6; zero model calls."""
import os
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v4.compiler import compose
from viewport_v4.contracts import check_local
from viewport_v4.gates import gate
from viewport_v6.compiler import compile_rn
from .evaluate_artifact_isolated_v4 import evaluate
from .feedback_v6 import replay
from .feedback_v5 import protected

OUT = ROOT / 'outputs/viewport-v8-repair-ablation-20261105'
N = OUT / 'fixed20-within-model-study-18-inputbinding1'
D = OUT / 'offline-feedback33-deepseek'
SNAP = N / 'measured-evidence-snapshots/2026-11-05T13-35-23.747790+00-00.json'


def run():
    D.mkdir(exist_ok=False)
    frozen = read(N / 'FREEZE.json')
    assert all(sha(p) == h for p, h in frozen.items())
    isolation = read(OUT/'offline-divider-axis-19/ISOLATION.json')
    project = Path(isolation['isolated_project'])
    dep = read(OUT/'offline-divider-axis-19/DEPENDENCY_PARITY.json')
    assert dep['all_bytes_equal'] and dep['copy'] == str(project)
    assert all(sha(project/p) == h for p,h in dep['files'].items())
    assert all(sha(project/p) == h for p,h in isolation['project_hashes'].items())
    sources = read(N / 'SOURCES.json'); gold = read(N / 'SOURCE_GOLD.json')['pages']
    snapshot = read(SNAP)
    rows = {(r['page'], r['arm']): r for r in snapshot['rows'] if r['model'] == 'deepseek-v4.1-flash'}
    bindings = {str(p): sha(p) for p in [SNAP, N/'SOURCES.json', N/'SOURCE_GOLD.json', N/'PROTOCOL.json', N/'FREEZE.json']}
    for p in (ROOT / 'research/viewport_v8').glob('*.py'):
        bindings[str(p)] = sha(p)
    for page in read(N/'PROTOCOL.json')['pages']:
        r = rows[page, 'minus_feedback']
        if r.get('render_folder'):
            source = Path(r['render_folder'])
            for name in ['local.json', 'shallow.json', 'STRONG_GATE.json', 'render/GeneratedScreen.json', 'render/GeneratedScreen.png']:
                bindings[str(source/name)] = sha(source/name)
    save(D/'PROTOCOL.json', {'created': now(), 'pages': read(N/'PROTOCOL.json')['pages'],
         'models': ['deepseek-v4.1-flash'], 'inputs': bindings, 'new_api_calls': 0,
         'source_arm': 'minus_feedback (orientation retained)',
         'sequence': ['margin_box', 'wrapping', 'minimum_tracks', 'source_gutters', 'blank_tracks', 'source_vertical_spacing'],
         'whole_group_axis_spacing_removed': True, 'no_score_selection': True,
         'all20_preserved_including_unavailable': True, 'not_first_generation': True,
         'formal_source_protocol_results_readonly': True, 'visual_acceptance': None})
    results, metrics = [], []
    for page in read(N/'PROTOCOL.json')['pages']:
        row = rows[page, 'minus_feedback']; baseline = row.get('render_folder')
        entry = sources[page]
        save(D/'PROGRESS.json', {'status': 'running', 'pid': os.getpid(), 'page': page, 'completed': len(results)})
        if not baseline:
            results.append({'page': page, 'status': 'unavailable_in_saved_input', 'original_generation_status': row['generation_status'], 'candidate': None})
            for arm in ('baseline', 'historical_full', 'feedback_v6'):
                metrics.append({'model': 'deepseek-v4.1-flash', 'page': page, 'arm': arm, 'render_folder': None})
            continue
        source = Path(baseline)
        def emit(folder, shallow, local, current_entry):
            checked = check_local(local, shallow, current_entry['preflight']['groups'])
            assert checked['valid'], checked['issues']
            folder.mkdir(parents=True, exist_ok=False)
            unified = compose(shallow, local, current_entry['preflight'])
            code, proof = compile_rn(unified)
            for name, value in [('shallow', shallow), ('local', local), ('unified-dsl', unified), ('COMPILE_PROOF', proof)]:
                save(folder/(name+'.json'), value)
            artifact = folder/'GeneratedScreen.tsx'; artifact.write_text(code)
            review = folder/'EXECUTION_REVIEW.json'
            save(review, {'source_sha256': sha(artifact), 'execution_review_passed': True,
                          'basis': 'Trusted frozen compiler of strict canonical DSL with protected content, hierarchy and leaf styles'})
            measured = evaluate(artifact, folder/'evaluation', current_entry, gold[page], review,
                                expo_dir=OUT/'offline-divider-axis-19/isolated-expo', port=8199)
            assert measured['status'] != 'render_failed', 'PRESERVE_LOCAL_FAILURE_NO_RETRY'
            # Link the exact capture into the stage interface; never copy or edit
            # formal files and never use the formal runner/port.
            (folder/'render').symlink_to(folder/'evaluation/render', target_is_directory=True)
            save(folder/'STRONG_GATE.json', gate(unified, read(folder/'render/GeneratedScreen.json')))
        final, final_gate = replay(source, D/('page-'+page), entry, emit=emit)
        proof = read(D/('page-'+page)/'RESULT.json')
        assert protected(read(source/'local.json')) == protected(read(final/'local.json'))
        changed = final != source
        measurement = read(final/'evaluation/RESULT.json') if changed else row['common_measurement']['result']
        results.append({'page': page, 'status': 'rendered' if changed else 'unchanged_reused',
                        'baseline': str(source), 'candidate': str(final),
                        'baseline_common': row['common_measurement']['result'], 'candidate_common': measurement,
                        'strong_gate_issues': len(final_gate['issues']),
                        'stage_changes': {s['kind']: len(s['changes']) for s in proof['steps']},
                        'content_and_leaf_styles_preserved': True, 'visual_acceptance': None})
        for arm, folder in [('baseline', source), ('historical_full', rows[page,'full']['render_folder']), ('feedback_v6', final)]:
            metrics.append({'model': 'deepseek-v4.1-flash', 'page': page, 'arm': arm, 'render_folder': str(folder)})
        save(D/'PARTIAL_RESULTS.json', {'rows': results, 'not_final': True})
        print(page, results[-1]['status'], results[-1]['stage_changes'], 'issues', len(final_gate['issues']), flush=True)
    assert all(sha(p) == h for p, h in frozen.items())
    assert all(sha(p) == h for p, h in bindings.items())
    save(D/'RESULTS.json', {'rows': results, 'new_api_calls': 0, 'history_unchanged': True, 'all20': len(results)==20,
                          'quality_and_visual_review_pending': True})
    save(D/'METRIC_INPUTS.json', {'sources': str(N/'SOURCES.json'), 'rows': metrics})
    save(D/'PROGRESS.json', {'status': 'renders_complete_metrics_pending', 'completed': len(results), 'pid': None})


if __name__ == '__main__': run()
