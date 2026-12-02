"""Keep already satisfied source text-center constraints satisfied after feedback."""
from paper_source_column_fit_v1 import source_rows
from paper_source_flow_v1 import fragments, nodes
from viewport_v8.source_layout import bind_tree, union


def source_regressions(local, entry, before, after):
    first, last = fragments(before), fragments(after)
    evidence = source_rows(entry)
    regressions = {}
    for group in local['locals']:
        gid = group['group_id']
        bound, ambiguous = bind_tree(group['root'], evidence[gid])
        for node in nodes(group['root']):
            key = node['id']
            if node['kind'] != 'text' or key not in bound or key in ambiguous or not first.get(key):
                continue
            if not last.get(key):
                regressions.setdefault(gid, []).append(dict(node=key, reason='missing rendered text'))
                continue
            source = bound[key]['source_box']
            a, b = union(first[key]), union(last[key])
            for axis in (0, 1):
                old = abs(a[axis]+a[axis+2]-source[axis]-source[axis+2])/2
                new = abs(b[axis]+b[axis+2]-source[axis]-source[axis+2])/2
                if old <= 8 and new > 8 + 1/64:
                    regressions.setdefault(gid, []).append(dict(node=key, axis=axis, before=old, after=new))
    return regressions
