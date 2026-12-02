"""Source-bound flex gutters for uniquely identified repeated columns.

Solve horizontal gutters once from source text centers and measured intrinsic
child footprints. No absolute leaf positioning, font change, image scoring,
generation selection, width compression, or ambiguous nearest-box binding.
"""
from copy import deepcopy
from .source_layout import bind_tree, union, direction
from viewport_v4.live import ocr_evidence


def repair(shallow, local, entry, diagnostics):
    out = deepcopy(local); changes = []; skipped = []
    geometry = {n['id']: n['box'] for n in diagnostics['dslGeometry']}
    fragments = {}
    for f in diagnostics['dslTextFragments']:
        fragments.setdefault(f['id'], []).extend(f['lineBoxes'])
    evidence = ocr_evidence(entry)
    def axis(n):
        return n.get('layout') if n['kind'] == 'button' else n['kind']
    def ids(n):
        return ([n['id']] if n['kind'] == 'text' else []) + [i for c in n.get('children', []) for i in ids(c)]
    for group in out['locals']:
        gid = group['group_id']; root = group['root']; row = root
        if axis(root) != 'row':
            continue
        # A single neutral row wrapper is a common source of intrinsic-width
        # under-allocation. Preserve the wrapper and repair only its flow styles.
        if len(root.get('children', [])) == 1 and axis(root['children'][0]) == 'row':
            row = root['children'][0]
        kids = row.get('children', [])
        if len(kids) < 2 or root['id'] not in geometry or row['id'] not in geometry:
            continue
        if any(axis(c) != 'column' or c['id'] not in geometry or
               any(c.get('style', {}).get(k, 0) != 0 for k in ('flex', 'marginLeft', 'marginRight')) for c in kids):
            continue
        if any(row.get('style', {}).get(k, 0) != 0 for k in ('marginLeft', 'marginRight', 'borderWidth')):
            continue
        bindings, _ = bind_tree(row, evidence.get(gid, []))
        if not all(c['id'] in bindings for c in kids):
            continue
        source = [bindings[c['id']] for c in kids]
        ocr_ids = [i for b in source for i in b['source_ocr_ids']]
        if len(ocr_ids) != len(set(ocr_ids)) or direction([b['source_box'] for b in source]) != 'row':
            continue
        desired = []
        for child, bound in zip(kids, source):
            text_ids = ids(child)
            if not text_ids or not all(i in fragments and fragments[i] for i in text_ids):
                break
            actual_text = union([b for i in text_ids for b in fragments[i]])
            actual_child = geometry[child['id']]
            delta = (bound['source_box'][0] + bound['source_box'][2] - actual_text[0] - actual_text[2]) / 2
            desired.append([actual_child[0] + delta, actual_child[2] + delta])
        if len(desired) != len(kids):
            continue
        box = geometry[root['id']]; border = root.get('style', {}).get('borderWidth', 0)
        if (desired[0][0] < box[0] + border or desired[-1][1] > box[2] - border or
                any(a[1] > b[0] for a, b in zip(desired, desired[1:]))):
            skipped.append({'group': gid, 'reason': 'source centers incompatible with unchanged child footprints'})
            continue
        def set_style(node, key, value):
            s = node['style']; old = s.get(key)
            if old != value:
                changes.append({'group': gid, 'node': node['id'], 'field': key, 'before_present': key in s,
                                'before': old, 'after': value, 'source_support': source})
                s[key] = value
        set_style(root, 'paddingLeft', desired[0][0] - box[0] - border)
        set_style(root, 'paddingRight', box[2] - border - desired[-1][1])
        set_style(root, 'justifyContent', 'flex-start')
        if row is not root:
            set_style(row, 'paddingLeft', 0)
            set_style(row, 'paddingRight', 0)
            set_style(row, 'width', desired[-1][1] - desired[0][0])
        set_style(row, 'justifyContent', 'flex-start')
        set_style(row, 'gap', 0)
        for index, child in enumerate(kids):
            set_style(child, 'marginLeft', 0 if index == 0 else desired[index][0] - desired[index-1][1])
    restored = deepcopy(out)
    def undo(node):
        for change in reversed(changes):
            if change['node'] == node['id']:
                if change['before_present']:
                    node['style'][change['field']] = change['before']
                else:
                    node['style'].pop(change['field'], None)
        for child in node.get('children', []):
            undo(child)
    for group in restored['locals']:
        undo(group['root'])
    assert restored == local, 'UNRECORDED_SOURCE_TRACK_MUTATION'
    return out, {'changes': changes, 'skipped': skipped,
                 'source_unique_semantics_only': True, 'content_typography_assets_tree_preserved': True,
                 'strict_rerender_required': True, 'selection': 'one analytic gutter solution, no score search'}
