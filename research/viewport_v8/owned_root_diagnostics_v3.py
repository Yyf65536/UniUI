"""Prospective interaction ownership validation, original validators unchanged."""
from .owned_root_diagnostics_v2 import validate as previous
from .interactive_ownership_v1 import diagnose, issues


def validate(value, groups, shallow, entry):
    result = previous(value, groups, shallow, entry)
    if result['pipeline_valid']:
        canonical = result['canonical']
        result['interaction_ownership'] = diagnose(canonical)
        ownership_errors = issues(canonical)
        for error in ownership_errors:
            gid = error['group']
            wire_nodes = value['groups'][gid]['nodes']
            matches = [(index, node) for index, node in enumerate(wire_nodes)
                       if gid+'__'+node['id'] == error['node']]
            assert len(matches) == 1, 'CANONICAL_TO_WIRE_OWNERSHIP_BINDING'
            index, node = matches[0]
            error['canonical_path'] = error['path']
            error['path'] = f'/groups/{gid}/nodes/{index}/parent'
            error['wire_node_id'] = node['id']
            error['wire_parent_id'] = node['parent']
        result['issues'] = [*result['issues'], *ownership_errors]
        result['pipeline_valid'] = not result['issues']
        result['diagnostic_version'] = 'owned_root_diagnostics_v3'
        result['prospective_constraint'] = 'exclusive_pressable_ancestry'
    return result
