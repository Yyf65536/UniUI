"""One complete-page source-owned-root readiness probe per legacy model."""
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from . import probe as engine
from . import probe_v3 as isolated
from .probe_v6 import defer_orientation, postprocess
from .producer_v9 import request
from .owned_root_wire import validate
from .transport_v2 import Client
from .replay import OUT


def configure(model):
    assert model in ('glm-5.3-flash', 'deepseek-v4.1-flash')
    isolated.configure(model)
    engine.Client = lambda root, cap: Client(root, model, cap)
    engine.N = OUT / ('owned-root-development-16-' + model)
    engine.PAGES = ['177']; engine.CAP = 8
    isolated.request = request; isolated.validate = validate
    engine.orientation = defer_orientation
    engine.feedback.postprocess = postprocess
    return engine.N


def prepare(model):
    n = configure(model); n.mkdir(exist_ok=False)
    entry = read(OUT / 'SOURCES.revision3.json')['177']
    save(n / 'SOURCES.json', {'177': entry})
    paths = list((ROOT / 'research').glob('viewport_v*/*.py'))
    paths += list((ROOT / 'research/viewport_v8').glob('*.cjs'))
    paths += list((ROOT / 'renderers').glob('*diagnostics*.js'))
    paths += [n / 'SOURCES.json', OUT / 'SOURCE_GOLD.v2.json', ROOT / 'src/uniui/llm.py', ROOT / 'scripts/local_pilot.py']
    for key in ('source', 'native_content', 'reference'):
        path = Path(entry['receipt'][key]); assert sha(path) == entry['receipt'][key+'_sha256']; paths.append(path)
    path = Path(entry['review']['ocr_path']); assert sha(path) == entry['review']['ocr_sha256']; paths.append(path)
    save(n / 'FREEZE.json', {str(p): sha(p) for p in paths})
    save(n / 'PROTOCOL.json', {'created': now(), 'model': model, 'pages': ['177'],
        'purpose': 'complete-page source-owned-root generation readiness, not formal20',
        'physical_cap': 8, 'combined_full_and_direct_two_model_cap': 22,
        'planned_initial_stages': 4, 'max_output_tokens': 16384, 'sdk_retries': 0,
        'structural_corrections_per_stage': 1, 'length_retry': False, 'geometry_paid_retry': False,
        'connection_attempts_max_including_history': 3, 'backoff_seconds': [5, 15],
        'other_provider_error': 'stop and preserve; no refusal/permission/balance bypass',
        'producer': 'producer_v9', 'validator': 'owned_root_wire then unchanged canonical/source gates',
        'root_contract': 'host binds source root extent; model supplies internal styles and hierarchy; forbidden root fields rejected, not stripped',
        'feedback': 'same ablation_pipeline.full used in development12',
        'geometry_thresholds_unchanged': True, 'content_and_font_shrink_forbidden': True,
        'no_score_reroll': True, 'all_available_renders_to_be_evaluated_despite_layout_failure': True,
        'availability_quality_and_conformance_reported_separately': True,
        'same_model_controls_only_no_model_ranking': True, 'historical_outputs_unchanged': True,
        'freeze_sha256': sha(n / 'FREEZE.json'), 'source_gold_sha256': sha(OUT / 'SOURCE_GOLD.v2.json')})
    save(n / 'PROGRESS.json', {'status': 'prepared', 'pid': None, 'pages': {}})


if __name__ == '__main__':
    import sys
    action, model = sys.argv[1:]
    if action == 'prepare': prepare(model)
    elif action == 'run': configure(model); engine.run()
    else: raise ValueError(action)
