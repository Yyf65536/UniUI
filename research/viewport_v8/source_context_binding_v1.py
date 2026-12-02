"""Disambiguate repeated text using an adjacent, unique source-column anchor.

Prospective adapter only. No generated coordinates, scores, fuzzy text matching,
node mutation or relaxed layout gates. Unresolved matches remain ambiguous.
"""
from copy import deepcopy
from .source_layout import bind_tree as original_bind, norm, texts, union


def bind_tree(root, evidence):
    bindings, ambiguous = original_bind(root, evidence)
    bindings = deepcopy(bindings)
    nodes = []
    def visit(node):
        nodes.append(node)
        for child in node.get('children', []): visit(child)
    visit(root)
    by_id = {e['source_ocr_id']: e for e in evidence}
    assert len(by_id) == len(evidence), 'DUPLICATE_SOURCE_OCR_ID'
    used = {i for n in nodes if n['kind'] == 'text' and n['id'] in bindings
            for i in bindings[n['id']]['source_ocr_ids']}

    def next_in_column(anchor, sign):
        box = anchor['canonical_box']
        candidates = []
        for item in evidence:
            b = item['canonical_box']
            width = min(box[2]-box[0], b[2]-b[0])
            overlap = min(box[2], b[2])-max(box[0], b[0])
            gap = b[1]-box[3] if sign == 1 else box[1]-b[3]
            if item is anchor or width <= 0 or overlap < .5*width or gap < 0:
                continue
            if gap > 2*max(box[3]-box[1], b[3]-b[1]): continue
            candidates.append((gap, item))
        if not candidates: return None
        minimum = min(gap for gap, _ in candidates)
        first = [item for gap, item in candidates if abs(gap-minimum) <= 1]
        # Source OCR duplicates/overlapping rows are never broken by array order.
        return first[0] if len(first) == 1 else None

    proposals = []
    for parent in nodes:
        axis = parent.get('layout') if parent['kind'] == 'button' else parent['kind']
        if axis != 'column': continue
        kids = parent.get('children', [])
        for index, child in enumerate(kids):
            if child['kind'] != 'text' or child['id'] in bindings: continue
            matches = [e for e in evidence if norm(e['text']) == norm(child['text'])]
            if not norm(child['text']) or len(matches) < 2: continue
            witnesses = []
            for offset, sign in ((-1, 1), (1, -1)):
                if not 0 <= index+offset < len(kids): continue
                sibling = kids[index+offset]; binding = bindings.get(sibling['id'])
                if sibling['kind'] != 'text' or not binding: continue
                if binding['method'] != 'unique exact subtree text' or len(binding['source_ocr_ids']) != 1: continue
                anchor = by_id[binding['source_ocr_ids'][0]]
                neighbor = next_in_column(anchor, sign)
                witnesses.append((sibling['id'], anchor['source_ocr_id'], neighbor))
            if not witnesses or any(w[2] is None or w[2] not in matches for w in witnesses): continue
            ids = {w[2]['source_ocr_id'] for w in witnesses}
            if len(ids) != 1 or ids & used: continue
            candidate = witnesses[0][2]
            proposals.append((child['id'], candidate, witnesses))
    for node_id, candidate, witnesses in proposals:
        source_id = candidate['source_ocr_id']
        if sum(c['source_ocr_id'] == source_id for _, c, _ in proposals) != 1: continue
        bindings[node_id] = {'source_box': candidate['canonical_box'],
            'source_ocr_ids': [source_id], 'method': 'unique adjacent source-column context',
            'context_anchors': [{'node': n, 'source_ocr_id': s} for n, s, _ in witnesses]}
    # Propagate only disjoint child bindings; original bindings stay untouched.
    for node in reversed(nodes):
        if node['id'] in bindings or not node.get('children'): continue
        visible = [c for c in node['children'] if texts(c)]
        if visible and all(c['id'] in bindings for c in visible):
            child_bindings = [bindings[c['id']] for c in visible]
            ids = [i for b in child_bindings for i in b['source_ocr_ids']]
            if len(ids) == len(set(ids)):
                bindings[node['id']] = {'source_box': union([b['source_box'] for b in child_bindings]),
                    'source_ocr_ids': ids, 'method': 'union of independently bound descendant text'}
    return bindings, [n for n in ambiguous if n not in bindings]
