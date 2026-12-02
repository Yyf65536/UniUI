"""Unique text correspondence, with explicit OCR-error evidence and no edits."""
from difflib import SequenceMatcher
from viewport_v8.source_layout import norm, texts, union, bind_tree


def bind(root, evidence):
    bindings, ambiguous = bind_tree(root, evidence)
    evidence = sorted(evidence, key=lambda x: (round(x['canonical_box'][1]/8), x['canonical_box'][0]))
    spans = {}
    for i in range(len(evidence)):
        for count in range(1, min(8, len(evidence)-i)+1):
            seq = evidence[i:i+count]
            spans[tuple(s['source_ocr_id'] for s in seq)] = seq

    def walk(node):
        children = node.get('children', [])
        for c in children:
            walk(c)
        if node['id'] in bindings:
            return
        key = norm(''.join(texts(node)))
        candidates = []
        if len(key) >= 8:
            for ids, seq in spans.items():
                target = norm(''.join(s['text'] for s in seq))
                score = SequenceMatcher(None, key, target, autojunk=False).ratio()
                # Icon OCR may prefix a container's caption, but not a text
                # leaf: retain the entire icon+text source box for that container.
                prefix = bool(children and len(target)-len(key) in (1, 2) and target.endswith(key))
                if score >= .90 or prefix:
                    candidates.append((1.0 if prefix else score, ids, seq, prefix))
            candidates.sort(key=lambda x: (-x[0], x[1]))
            if candidates and (len(candidates) == 1 or candidates[0][0]-candidates[1][0] >= .08):
                score, ids, seq, prefix = candidates[0]
                bindings[node['id']] = dict(source_box=union([s['canonical_box'] for s in seq]),
                    source_ocr_ids=list(ids), method='unique OCR-tolerant correspondence',
                    similarity=score, container_icon_prefix=prefix, text_unchanged=True)
                return
        visible = [c for c in children if texts(c)]
        if visible and all(c['id'] in bindings for c in visible):
            bs = [bindings[c['id']] for c in visible]
            ids = [i for b in bs for i in b['source_ocr_ids']]
            if len(ids) == len(set(ids)):
                bindings[node['id']] = dict(source_box=union([b['source_box'] for b in bs]),
                    source_ocr_ids=ids, method='union of unique descendant correspondences')
    walk(root)
    return bindings
