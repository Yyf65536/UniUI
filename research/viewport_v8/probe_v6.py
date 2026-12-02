"""Bounded source-coordinate validation; historical development8 stays frozen."""
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from . import probe as engine
from . import probe_v3 as isolated
from .producer_v6 import request
from .diagnostics_v3 import validate
from .ablation_pipeline import run as offline_pipeline
from .replay import OUT

PAGES = ['177']
CAP = 8


def defer_orientation(shallow, local, entry):
    return shallow, local, {'changes': [], 'deferred_to': 'ablation_pipeline.full'}


def postprocess(folder, shallow, local, entry, initial, result):
    rows = offline_pipeline(initial, folder / 'unified-feedback', entry, arms=('full',))
    final = Path(rows[0]['final_folder'])
    return final, read(final / 'STRONG_GATE.json'), rows


def configure(model):
    assert model in ('glm-5.3-flash', 'deepseek-v4.1-flash')
    isolated.configure(model)
    engine.N = OUT / ('full-page-development-12-' + model)
    engine.PAGES = PAGES
    engine.CAP = CAP
    isolated.request = request
    isolated.validate = validate
    engine.orientation = defer_orientation
    engine.feedback.postprocess = postprocess
    return engine.N


def prepare(model):
    n = configure(model)
    n.mkdir(exist_ok=False)
    sources = read(OUT / 'SOURCES.revision3.json')
    save(n / 'SOURCES.json', {p: sources[p] for p in PAGES})
    compatibility = read(OUT / 'GOLD_COMPATIBILITY.revision3.json')
    assert sha(OUT / 'SOURCES.revision3.json') == compatibility['source3_sha256']
    assert sha(OUT / 'SOURCE_GOLD.v2.json') == compatibility['source_gold_v2_sha256']
    files = list((ROOT / 'research').glob('viewport_v*/*.py'))
    files += list((ROOT / 'research/viewport_v8').glob('*.cjs'))
    files += list((ROOT / 'renderers').glob('*diagnostics*.js'))
    files += [n / 'SOURCES.json', OUT / 'SOURCE_GOLD.v2.json', OUT / 'GOLD_COMPATIBILITY.revision3.json',
              ROOT / 'src/uniui/llm.py', ROOT / 'scripts/local_pilot.py']
    for p in PAGES:
        entry = sources[p]
        for key in ('source', 'native_content', 'reference'):
            path = Path(entry['receipt'][key])
            assert sha(path) == entry['receipt'][key + '_sha256']
            files.append(path)
        path = Path(entry['review']['ocr_path'])
        assert sha(path) == entry['review']['ocr_sha256']
        files.append(path)
    save(n / 'FREEZE.json', {str(p): sha(p) for p in files})
    save(n / 'PROTOCOL.json', {
        'created': now(), 'model': model, 'pages': PAGES,
        'scope': 'one complete development page per model, prospective source-coordinate revision; not formal20',
        'planned_initial_stages': 4, 'physical_cap': CAP, 'combined_two_model_cap': 16,
        'max_output_tokens': 16384, 'sdk_retries': 0, 'structural_corrections_per_stage': 1,
        'length_retry': False, 'connection_attempts_max_including_history': 3, 'backoff_seconds': [5, 15],
        'other_provider_errors': 'stop and preserve; refusal/permission/balance never bypassed',
        'producer': 'producer_v6', 'validator': 'diagnostics_v3',
        'feedback': 'ablation_pipeline.full; deferred source/divider orientation then wrapping and feedback_v4',
        'source': 'revision3; same source geometry, OCR, images, topology and gold as development8',
        'source_change': 'local coordinate presentation and two underlay/overlay descriptions clarified',
        'same_methods_across_models': True, 'canonical_constraints_unchanged': True,
        'old_results_unchanged': True, 'no_geometry_paid_retry': True, 'no_score_reroll': True,
        'first_raw_first_pipeline_first_geometry_final_geometry_separate': True,
        'stop_after_this_one_page': True, 'source_gold_sha256': sha(OUT / 'SOURCE_GOLD.v2.json'),
        'freeze_sha256': sha(n / 'FREEZE.json'),
        'credentials': 'independent legacy credential only; official key never sent to legacy endpoint',
        'credits': 'borrowed GUIGroup; historical development sample, not independent evaluation',
        'success_requires': 'source geometry, component/label positions, real control checks and layout review',
        'comparison': 'within each model; before/after development evidence not a controlled causal estimate'})
    save(n / 'PROGRESS.json', {'status': 'prepared', 'pid': None, 'pages': {}})


if __name__ == '__main__':
    import sys
    action, model = sys.argv[1:]
    if action == 'prepare':
        prepare(model)
    elif action == 'run':
        configure(model)
        engine.run()
    else:
        raise ValueError(action)
