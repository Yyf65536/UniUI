"""One strict stage executor and explicit failure phases for all providers."""
from viewport_v4.common import save
from viewport_v3.errors import parse_json, ContractError
from viewport_v3.contracts import check_shallow
from viewport_v3_live.wire import lower_shallow
from viewport_v3_live.client import TerminalBatch
from viewport_v4.live import base
from viewport_v8.owned_root_diagnostics_v2 import validate
from viewport_v8.correction_context_v1 import build
from .requests import request


def validate_response(text, kind, entry, groups, shallow=None, background=None):
    value, errors = parse_json(text, kind)
    result = {'raw_wire_valid': False, 'canonical_valid': False, 'pipeline_valid': False,
              'canonical': None, 'issues': errors, 'normalizations': []}
    phase = 'json_parse'
    if not errors:
        if kind == 'local':
            result = validate(value, groups, shallow, entry)
            phase = ('wire_schema' if not result['raw_wire_valid'] else
                     'canonical_structure' if not result['canonical_valid'] else 'source_contract')
        elif kind == 'shallow':
            phase = 'shallow_contract'
            try:
                canonical = base.check(check_shallow(lower_shallow(value, groups, background), groups))
                result.update(raw_wire_valid=True, canonical_valid=True, pipeline_valid=True,
                              canonical=canonical, issues=[])
            except ContractError as exc:
                result['issues'] = exc.issues
        else:
            raise ValueError('UNKNOWN_DSL_STAGE')
    result['failure_phase'] = None if result['pipeline_valid'] else phase
    return value, result


def stage(client, folder, page, kind, index, entry, groups, images, shallow=None,
          background=None, *, model, source_advances=None):
    dest = folder / f'{kind}-{index:02d}'
    dest.mkdir()
    correction = None
    for attempt in (1, 2):
        body, bindings = request(model, kind, entry, groups, images, shallow, background,
                                 correction, source_advances=source_advances)
        # Provider terminal errors propagate; never consume a structural retry.
        text, _ = client.call(f'p{page}-{kind}{index}-v{attempt}', body, bindings)
        (dest / f'v{attempt}.txt').write_text(text)
        value, report = validate_response(text, kind, entry, groups, shallow, background)
        save(dest / f'v{attempt}.DIAGNOSTICS.json', report)
        if report['pipeline_valid']:
            accepted = dict(canonical=report['canonical'], attempt=attempt,
                            raw_first=attempt == 1, pipeline_first=attempt == 1,
                            raw_wire_first=attempt == 1 and report['raw_wire_valid'],
                            normalizations=report['normalizations'], group_ids=[g['id'] for g in groups])
            save(dest / 'ACCEPTED.json', accepted)
            return report['canonical'], accepted
        save(dest / f'v{attempt}.REJECTED.json', report)
        correction = build(text, value, report['issues'])
        if attempt == 1:
            save(dest / 'CORRECTION_CONTEXT.json', correction)
    raise TerminalBatch(f'STRUCTURAL_CORRECTION_EXHAUSTED:{kind}-{index}')
