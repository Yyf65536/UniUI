"""Prospective exclusive interaction ownership with source-width guidance with the unchanged single-correction stage.

Explicit per-call model identity, same validators and correction budget.
Not wired into the completed frozen study; client is supplied by the caller.
"""
from viewport_v4.common import save
from viewport_v3.errors import parse_json, ContractError
from viewport_v3.contracts import check_shallow
from viewport_v3_live.wire import lower_shallow
from viewport_v3_live.client import TerminalBatch
from . import probe as engine
from .producer_v15 import request
from .owned_root_diagnostics_v3 import validate
from .correction_context_v1 import build


def stage(client, folder, page, kind, index, entry, chunk, images, shallow=None, background=None, *, model, source_advances=None):
    dest = folder / f'{kind}-{index:02d}'
    dest.mkdir()
    correction = None
    for attempt in (1, 2):
        body, bindings = request(model, kind, entry, chunk, images, shallow, background, correction, source_advances=source_advances)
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
        correction = build(text, value, diagnostics['issues'])
        if attempt == 1:
            save(dest / 'CORRECTION_CONTEXT.json', correction)
    raise TerminalBatch(f'STRUCTURAL_CORRECTION_EXHAUSTED:{kind}-{index}')

