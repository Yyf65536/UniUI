"""Graph-cardinality diagnostics plus unchanged V2 acceptance rules."""
from .diagnostics_v2 import validate as previous
from .tree_diagnostics import diagnose


def validate(value, groups, shallow, entry):
    result = previous(value, groups, shallow, entry)
    graph = diagnose(value)
    if graph:
        # These are earlier descriptions of the same rejected graph, not a
        # second acceptance route or a new restriction on a valid program.
        assert not result['pipeline_valid'], 'GRAPH_DIAGNOSTIC_ACCEPTANCE_DISAGREEMENT'
        result['issues'] = graph + result['issues']
    return result
