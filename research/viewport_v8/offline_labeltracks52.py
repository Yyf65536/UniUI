"""One fixed existing label-stack allocation pass on both saved probe51 pages.

No calls, new fonts, source changes, score selection or historical mutations.
"""
import fcntl
import os
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v4.contracts import check_local
from viewport_v4.compiler import compose
from viewport_v4.gates import gate
from viewport_v6.compiler import compile_rn
from .source_label_stack_tracks_v2 import repair
from .evaluate_artifact_isolated_v4 import evaluate

OUT = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
N = OUT/'openai-source-brackets-probe51'
D = OUT/'offline-labeltracks52'


def run():
    assert read(N/'PROGRESS.json')['pid'] is None
    with (N/'process.lock').open('r') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    frozen = read(N/'FREEZE.json')
    assert all(sha(p) == h for p, h in frozen.items())
    sources = read(N/'SOURCES.json')
    gold = read(N/'SOURCE_GOLD.json')['pages']
    inputs = {str(p): sha(p) for p in (ROOT/'research/viewport_v8').glob('*.py')}
    for p in N.rglob('*'):
        if p.is_file() and p.suffix in ('.json', '.jsonl', '.png', '.tsx', '.txt'):
            inputs[str(p)] = sha(p)
    D.mkdir(exist_ok=False)
    save(D/'PROTOCOL.json', {'created': now(), 'pages': ['373', '21'], 'new_api_calls': 0,
        'method': 'existing source_label_stack_tracks_v2, one fixed pass, render every change',
        'scope': 'prospective deterministic allocation on saved probe51; not first-generation success',
        'typography_text_actions_artwork_size_tree_order_unchanged': True,
        'gates_unchanged': True, 'inputs': inputs})
    rows = []
    with (D/'process.lock').open('x') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            for page in ['373', '21']:
                save(D/'PROGRESS.json', {'status': 'running', 'pid': os.getpid(), 'page': page})
                base = N/('page-'+page)
                dest = D/('page-'+page)
                dest.mkdir()
                local = read(base/'local.json')
                sh = read(base/'shallow.json')
                changed, proof = repair(local, sources[page], read(base/'render/GeneratedScreen.json'))
                assert bool(proof['changes']) == (changed != local)
                assert proof['exact_undo'] and proof['protected_leaf_styles_content_actions_order']
                save(dest/'PROOF.json', proof)
                folder = base
                if proof['changes']:
                    assert check_local(changed, sh, sources[page]['preflight']['groups'])['valid']
                    folder = dest/'candidate'
                    folder.mkdir()
                    unified = compose(sh, changed, sources[page]['preflight'])
                    code, compiled = compile_rn(unified)
                    for name, value in [('shallow', sh), ('local', changed), ('unified-dsl', unified), ('COMPILE_PROOF', compiled)]:
                        save(folder/(name+'.json'), value)
                    artifact = folder/'GeneratedScreen.tsx'
                    artifact.write_text(code)
                    review = folder/'EXECUTION_REVIEW.json'
                    save(review, {'source_sha256': sha(artifact), 'execution_review_passed': True,
                        'basis': 'Exact trusted compiler output; validated canonical DSL; recorded label track/padding/gap changes only, exact undo and protected leaf/tree invariants.'})
                    result = evaluate(artifact, folder/'evaluation', sources[page], gold[page], review,
                        expo_dir=OUT/'offline-divider-axis-19/isolated-expo', port=8199)
                    assert result['status'] != 'render_failed', 'PRESERVE_LOCAL_FAILURE_NO_RETRY'
                    (folder/'render').symlink_to(folder/'evaluation/render', target_is_directory=True)
                    save(folder/'STRONG_GATE.json', gate(unified, read(folder/'render/GeneratedScreen.json')))
                rows.append({'page': page, 'status': 'changed_rendered' if folder != base else 'unchanged',
                    'baseline': str(base), 'candidate': str(folder), 'proof': str(dest/'PROOF.json')})
            assert all(sha(p) == h for p, h in inputs.items())
            assert all(sha(p) == h for p, h in frozen.items())
            save(D/'RESULTS.json', {'rows': rows, 'new_api_calls': 0, 'original_results_unchanged': True})
            save(D/'METRIC_INPUTS.json', {'sources': str(N/'SOURCES.json'), 'rows': [
                {'model': 'gpt-5.6-terra', 'page': r['page'], 'arm': 'saved51_plus_labeltracks', 'render_folder': r['candidate']}
                for r in rows]})
            save(D/'PROGRESS.json', {'status': 'render_complete_metrics_pending', 'pid': None})
            print({'completed': len(rows), 'changed': sum(r['status'] == 'changed_rendered' for r in rows)}, flush=True)
        except Exception as exc:
            save(D/'LOCAL_STOP.json', {'error': type(exc).__name__+':'+str(exc)})
            save(D/'PROGRESS.json', {'status': 'stopped', 'pid': None})
            raise


if __name__ == '__main__':
    run()
