"""Aggregate independent source errors with schema errors before correction.

The raw response is immutable. Equivalent dialect normalization has its own
receipt; raw wire, canonical schema and complete pipeline validity are distinct.
"""
from viewport_v3.errors import ContractError, issue
from viewport_v4.contracts import check_local
from .flat_wire import diagnose, lower
from .lossless_aliases import normalize
from .pre_render import check as canonical_source_check


def source_errors(value, entry):
    errors = []
    groups = {g['id']: g for g in entry['preflight']['groups']}
    transparent = {l['node']['id'] for l in entry['preflight']['topology']['layers']
                   if l['relation'] == 'non_occluding'}
    if not isinstance(value, dict) or not isinstance(value.get('groups'), dict):
        return errors
    for gid, group in value['groups'].items():
        if gid not in groups or not isinstance(group, dict):
            continue
        path = '/groups/' + gid
        style = group.get('style')
        if isinstance(style, dict):
            box = groups[gid]['box']
            for axis, size, before, after in [(0, 'width', 'marginLeft', 'marginRight'),
                                             (1, 'height', 'marginTop', 'marginBottom')]:
                values = [style.get(size), style.get(before, 0), style.get(after, 0)]
                if all(type(v) in (int, float) for v in values):
                    limit = box[axis + 2] - box[axis]
                    if sum(values) > limit + 1:
                        errors.append(issue('source_layout', 'ROOT_EXPLICIT_EXTENT_EXCEEDS_OWNERSHIP',
                            path + '/style/' + size, {'maximum_extent': limit, 'tolerance': 1},
                            {'size': values[0], 'margins': values[1:], 'extent': sum(values)}, group=gid))
        owners = [(path, group)]
        if isinstance(group.get('nodes'), list):
            owners += [(path + '/nodes/' + str(i), node) for i, node in enumerate(group['nodes'])
                       if isinstance(node, dict)]
        if gid in transparent:
            for p, owner in owners:
                s = owner.get('style')
                if isinstance(s, dict) and 'backgroundColor' in s:
                    errors.append(issue('layer', 'NONOCCLUDING_LAYER_OPAQUE_FILL',
                        p + '/style/backgroundColor', 'existing non-occluding layer has no opaque fills',
                        s['backgroundColor'], group=gid, node=owner.get('id', 'root')))
    return errors


def validate(value, groups, shallow, entry):
    raw_errors = diagnose(value, groups)
    independent = source_errors(value, entry)
    receipt = {'raw_wire_valid': not raw_errors, 'raw_wire_errors': raw_errors,
               'normalizations': [], 'canonical_valid': False, 'source_contract_valid': not independent,
               'pipeline_valid': False, 'canonical': None, 'issues': []}
    try:
        normalized, receipt['normalizations'] = normalize(value, shallow)
        canonical, binding = lower(normalized, groups, shallow)
        result = check_local(canonical, shallow, groups)
        if not result['valid']:
            raise ContractError(result['issues'])
        receipt.update(canonical_valid=True, binding=binding)
        checked = canonical_source_check(canonical, entry)
        # Independent wire checks and unchanged canonical source checks must agree.
        assert bool(independent) == bool(checked['issues']), 'SOURCE_DIAGNOSTIC_PARITY'
        if independent:
            raise ContractError(independent)
        receipt.update(pipeline_valid=True, canonical=canonical)
    except ContractError as error:
        receipt['issues'] = error.issues + [e for e in independent if e not in error.issues]
    return receipt
