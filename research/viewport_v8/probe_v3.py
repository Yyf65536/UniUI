"""Bounded, stage-isolated diagnostic probe; not the fixed20 study.

Same producer, validators, deterministic feedback and caps for each model.
Historical modules are composed in memory; their files are never edited.
"""
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v3.errors import parse_json, ContractError
from viewport_v3.contracts import check_shallow
from viewport_v3_live.wire import lower_shallow
from viewport_v3_live.client import TerminalBatch
from viewport_v7.deepseek_client_confirmed import Client as LegacyClient
from . import probe as engine
from .producer_v3 import request
from .diagnostics_v2 import validate
from .feedback_v3 import replay
from .replay import OUT

PAGES = ['2', '177']
CAP = 24
ORIGINAL_PAGE = engine.page


def stage(client, folder, page, kind, index, entry, chunk, images, shallow=None, background=None):
    dest = folder / f'{kind}-{index:02d}'
    dest.mkdir()
    correction = None
    for attempt in (1, 2):
        body, bindings = request(engine.MODEL, kind, entry, chunk, images, shallow, background, correction)
        text, raw = client.call(f'p{page}-{kind}{index}-v{attempt}', body, bindings)
        (dest / f'v{attempt}.txt').write_text(text)
        value, errors = parse_json(text, kind)
        diagnostics = {'raw_wire_valid': False, 'canonical_valid': False,
                       'pipeline_valid': False, 'issues': errors, 'normalizations': []}
        if not errors:
            if kind == 'local':
                diagnostics = validate(value, chunk, shallow, entry)
            else:
                try:
                    canonical = engine.base.check(check_shallow(lower_shallow(value, chunk, background), chunk))
                    diagnostics.update(raw_wire_valid=True, canonical_valid=True, pipeline_valid=True,
                                       canonical=canonical, issues=[])
                except ContractError as error:
                    diagnostics['issues'] = error.issues
        save(dest / f'v{attempt}.DIAGNOSTICS.json', diagnostics)
        if diagnostics['pipeline_valid']:
            accepted = {'canonical': diagnostics['canonical'], 'attempt': attempt,
                        'raw_first': attempt == 1, 'pipeline_first': attempt == 1,
                        'raw_wire_first': attempt == 1 and diagnostics['raw_wire_valid'],
                        'normalizations': diagnostics['normalizations'], 'group_ids': [g['id'] for g in chunk]}
            save(dest / 'ACCEPTED.json', accepted)
            print(page, kind, index, 'accepted', attempt, 'raw_wire', diagnostics['raw_wire_valid'], flush=True)
            return diagnostics['canonical'], accepted
        save(dest / f'v{attempt}.REJECTED.json', diagnostics)
        correction = {'previous_output': value, 'errors': diagnostics['issues']}
    raise TerminalBatch(f'STRUCTURAL_CORRECTION_EXHAUSTED:{kind}-{index}')


def postprocess(folder, shallow, local, entry, initial, result):
    final, result = replay(initial, folder / 'feedback-v3', entry)
    return final, result, read(folder / 'feedback-v3/RESULT.json')['steps']


def page(client, ident, entry):
    row = ORIGINAL_PAGE(client, ident, entry)
    row.pop('raw_first_schema', None)
    stages = [read(p) for p in sorted((engine.N / f'page-{ident}').glob('*/ACCEPTED.json'))]
    row.update(first_pipeline_contract=all(s['pipeline_first'] for s in stages),
               first_raw_wire_schema=all(s['raw_wire_first'] for s in stages),
               normalized_fields=sum(len(s['normalizations']) for s in stages),
               comparison_unit='within model; development diagnostics, not model ranking')
    return row


def configure(model):
    assert model in ('glm-5.3-flash', 'deepseek-v4.1-flash', 'gpt-5.6-terra')
    engine.N = OUT / ('development-3-' + model)
    engine.MODEL = model
    engine.PAGES = PAGES
    engine.CAP = CAP
    engine.stage = stage
    engine.page = page
    engine.feedback.postprocess = postprocess
    if model != 'gpt-5.6-terra':
        engine.Client = lambda root, cap: LegacyClient(root, model, cap)
    return engine.N


def prepare(model):
    dest = configure(model)
    dest.mkdir(exist_ok=False)
    sources = read(OUT / 'SOURCES.revision2.json')
    save(dest / 'SOURCES.json', {p: sources[p] for p in PAGES})
    paths = list((ROOT / 'research').glob('viewport_v*/*.py')) + [dest / 'SOURCES.json',
        ROOT / 'src/uniui/llm.py', ROOT / 'scripts/local_pilot.py']
    for p in PAGES:
        entry = sources[p]
        for key in ['source', 'native_content', 'reference']:
            path = Path(entry['receipt'][key])
            assert sha(path) == entry['receipt'][key + '_sha256']
            paths.append(path)
        path = Path(entry['review']['ocr_path'])
        assert sha(path) == entry['review']['ocr_sha256']
        paths.append(path)
    save(dest / 'FREEZE.json', {str(p): sha(p) for p in paths})
    protocol = {'created': now(), 'model': model, 'pages': PAGES,
        'scope': 'two fixed development pages; not formal20 controls or ablations',
        'physical_cap': CAP, 'planned_initial_stages': 12, 'max_output_tokens': 16384,
        'sdk_retries': 0, 'structural_corrections_per_stage': 1, 'length_retry': False,
        'connection_attempts_including_history': 3, 'backoff_seconds': [5, 15],
        'other_provider_errors': 'stop and preserve; no refusal, permission or balance bypass',
        'producer': 'viewport_v8.producer_v3', 'validation': 'viewport_v8.diagnostics_v2',
        'feedback': 'source orientation, minimum repeated-label widths, axis-specific spacing',
        'raw_schema_canonical_and_pipeline_counts_separate': True,
        'model_specific_repairs': False, 'new_geometry_paid_retry': False,
        'source_revision': sha(dest / 'SOURCES.json'), 'freeze_sha256': sha(dest / 'FREEZE.json'),
        'content_fonts_actions_assets_hierarchy_preserved': True, 'old_results_read_only': True,
        'trial_success_requires_layout_evidence_not_just_geometry': True,
        'formal20_readiness': 'not established; this probe can still fail'}
    if model == 'gpt-5.6-terra':
        protocol.update(system_proxy=engine.system_proxy(), credentials='official.env only api.openai.com/v1')
    else:
        protocol.update(credentials='independent legacy only', model_aliases=read(
            ROOT / 'research/viewport_v7/DEEPSEEK_MODEL_PREFERENCE.json') if model.startswith('deepseek') else [model])
    save(dest / 'PROTOCOL.json', protocol)
    save(dest / 'PROGRESS.json', {'status': 'prepared', 'pid': None, 'pages': {}})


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
