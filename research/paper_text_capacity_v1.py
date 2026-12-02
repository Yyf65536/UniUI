"""Restore a source single line by reclaiming a singleton wrapper's padding."""
from copy import deepcopy

from paper_source_column_fit_v1 import source_rows
from paper_source_flow_v1 import fragments, nodes, width
from viewport_v8.source_context_binding_v1 import bind_tree


def repair(local, entry, diagnostics):
    revised = deepcopy(local)
    boxes = {n['id']: n['box'] for n in diagnostics['dslGeometry']}
    lines = fragments(diagnostics)
    evidence = source_rows(entry)
    proofs = []
    for group in revised['locals']:
        gid = group['group_id']
        bound, ambiguous = bind_tree(group['root'], evidence[gid])
        for parent in nodes(group['root']):
            kids = parent.get('children', [])
            if parent['kind'] not in ('row', 'column') or len(kids) != 1 or kids[0]['kind'] != 'text':
                continue
            child = kids[0]
            key = child['id']
            if (key not in bound or key in ambiguous or len(bound[key]['source_ocr_ids']) != 1
                    or len(lines.get(key, [])) <= 1 or '\n' in child['text']
                    or any(child['style'].get(k, 0) for k in ('width', 'maxWidth', 'marginLeft', 'marginRight', 'flex'))):
                continue
            source = bound[key]['source_box']
            box = boxes[parent['id']]
            style = parent['style']
            border = style.get('borderWidth', 0)
            left = source[0] - box[0] - border
            right = style.get('paddingRight', style.get('padding', 0))
            intrinsic = sum(width(line) for line in lines[key]) + 2
            available = width(box) - 2*border - left - right
            if left < 0 or intrinsic > available or left >= style.get('paddingLeft', style.get('padding', 0)):
                continue
            style.update(paddingLeft=left, alignItems='flex-start')
            if parent['kind'] == 'row':
                style['justifyContent'] = 'flex-start'
            proofs.append(dict(group=gid, node=key, parent=parent['id'], source=source,
                               parent_box=box, intrinsic_width=intrinsic, available_width=available))
    return revised, proofs
