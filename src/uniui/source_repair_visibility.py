"""Expose safe source conflicts alongside bounds, never accept invalid DSL."""
from copy import deepcopy

from .group_checkpoints import digest

CONTRACT = 'source_repair_visibility_v1'


def validate_config(config):
    from .source_occurrence_identity import CONTRACTS as IDENTITY_CONTRACTS
    flag = config.get('source_repair_visibility_contract')
    if flag not in (None, CONTRACT):
        raise ValueError('UNKNOWN_SOURCE_REPAIR_VISIBILITY_CONTRACT')
    if flag and any(config.get(k) != v for k, v in {
        'source_pipeline_revision': 'source_execution_v6',
        'grouping_mode': 'grounded_v1',
        'source_content_contract': 'source_execution_v2',
        'local_structure': 'semantic_leaves_v1',
        'local_property_issue_contract': 'independent_v1',
        'local_object_contract': 'json_object_v2',
        'source_control_role_contract': 'source_prefit_label_responsibility_v1',
    }.items()):
        raise ValueError('SOURCE_REPAIR_VISIBILITY_REQUIRES_BOUND_TYPED_SOURCE')
    if flag and config.get('source_occurrence_identity_contract') not in IDENTITY_CONTRACTS:
        raise ValueError('SOURCE_REPAIR_VISIBILITY_REQUIRES_BOUND_TYPED_SOURCE')
    return flag


def bounds_only(errors):
    return bool(errors) and all(isinstance(e, str) and
        ':CHILD_OUTSIDE_PARENT:' in e for e in errors)


def assess(children, parent, errors,*,text_delegate_contract=None):
    """No repairs: all schemas must pass; only containment may be invalid.

    Recompute rather than trusting caller error labels. Original errors remain
    fatal. The real compiler's schema check is run without rendering or calls.
    """
    from .grouping import validate_local
    from .local_structure import structure_errors
    from .local_object_contract import independent_property_errors
    from .source_execution_contract import executable_schema_errors
    local, _ = validate_local(children, parent)
    blocking = [e for e in local if ':CHILD_OUTSIDE_PARENT:' not in e]
    blocking += structure_errors(children, 'semantic_leaves_v1')
    if not blocking:
        blocking += independent_property_errors(children, actionable=True)
    if not blocking:
        blocking += executable_schema_errors(children, parent,text_delegate_contract=text_delegate_contract)
    permitted = not errors or bounds_only(errors)
    eligible = permitted and not blocking
    return {'eligible': eligible, 'mode': 'joint_bounds_source' if errors and eligible
            else 'ordinary_source' if eligible else 'schema_abstention',
            'blocking_errors': blocking, 'caller_errors_permitted': permitted,
            'recomputed_bounds_errors': [e for e in local if ':CHILD_OUTSIDE_PARENT:' in e]}


def record(children, parent, evidence, errors, source_bindings, responsibility,*,text_delegate_contract=None):
    data = {'schema': CONTRACT, 'children': deepcopy(children), 'parent': deepcopy(parent),
            'pre_source_errors': deepcopy(errors), 'readiness': assess(children, parent, errors,text_delegate_contract=text_delegate_contract),
            'evidence_sha256': digest(evidence), 'source_bindings': deepcopy(source_bindings),
            'responsibility_sha256': (responsibility or {}).get('binding_sha256'),
            'source_evaluated': False, 'source_errors': [],
            'policy': 'Expose all safe source conflicts before the one existing repair. '
                'Original bounds/schema thresholds, pending responsibility and cumulative '
                'repair limits remain. No automatic coordinate, content or ownership edits.'}
    if text_delegate_contract is not None:data['text_delegate_contract']=text_delegate_contract
    return data
