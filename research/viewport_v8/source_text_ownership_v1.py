"""Advisory cross-group duplicate evidence; never edits or rejects a DSL.

Uses existing source OCR ownership, which can be incomplete or imperfect.
No metric, acceptance threshold, compiler output, or first-pass label changes.
"""
import unicodedata
from collections import defaultdict


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKC', text) if c.isalnum()).lower()


def source_index(evidence):
    rows = []; seen = set()
    for group, items in evidence.items():
        for item in items:
            identity = item['source_ocr_id']
            if identity in seen:
                raise ValueError('SOURCE_OCR_ID_ASSIGNED_MORE_THAN_ONCE')
            seen.add(identity)
            rows.append({'source_ocr_id': identity, 'group': group,
                         'text': item['text'], 'normalized': normalized(item['text'])})
    return rows


def walk(node, path):
    yield node, path
    for i, child in enumerate(node.get('children', [])):
        yield from walk(child, path + '/children/' + str(i))


def diagnose(local, evidence):
    source = source_index(evidence)
    occurrences = defaultdict(list); leaf_count = 0; eligible_count = 0
    for i, component in enumerate(local['locals']):
        group = component['group_id']
        for node, path in walk(component['root'], f'/locals/{i}/root'):
            # Placeholders and editable values are intentionally not treated as
            # visible labels. Nontext nodes/actions are never rewritten.
            if node.get('kind') != 'text' or not isinstance(node.get('text'), str):
                continue
            leaf_count += 1
            token = normalized(node['text'])
            if len(token) < 4:
                continue
            eligible_count += 1
            occurrences[token].append({'group': group, 'node': node['id'],
                                       'text': node['text'], 'canonical_path': path})
    findings = []
    ambiguous_source_tokens = []
    for token, nodes in sorted(occurrences.items()):
        # Require an exact normalized repeated output label in multiple groups
        # AND a copy in a source-supported group. A single relocated label or
        # source text absent from OCR is not diagnosed as a duplicate here.
        if len({n['group'] for n in nodes}) < 2:
            continue
        matches = [r for r in source if token in r['normalized']]
        owners = {r['group'] for r in matches}
        if not owners:
            continue
        supported = [n for n in nodes if n['group'] in owners]
        extras = [n for n in nodes if n['group'] not in owners]
        if len(owners) > 1:
            ambiguous_source_tokens.append({'token': token, 'possible_groups': sorted(owners)})
        if not supported or not extras:
            continue
        findings.append({'code': 'ADVISORY_CROSS_GROUP_TEXT_COPY',
                         'normalized_text': token, 'source_matches': matches,
                         'source_supported_output_nodes': supported,
                         'output_nodes_outside_source_owner_set': extras,
                         'assessment': 'Review source image; OCR ownership is evidence, not exhaustive ground truth.',
                         'automatic_rejection': False, 'automatic_deletion': False})
    return {'schema': 'source-text-ownership-advisory-v1',
            'source_rows': len(source), 'text_leaves': leaf_count,
            'eligible_text_leaves': eligible_count,
            'selection_rule': 'at least4normalized alphanumeric characters, exact duplicate output labels across groups, at least one source-supported copy',
            'findings': findings, 'ambiguous_source_tokens': ambiguous_source_tokens,
            'content_mutated': False, 'acceptance_changed': False,
            'limits': ['OCR may miss or misrecognize legitimate repetitions.',
                       'Source ownership uses the frozen upstream assignment; not an independent grouping oracle.',
                       'Short text, paraphrases, split labels, and single relocated labels are outside detection scope.',
                       'No page success or visual quality is inferred from the absence of findings.']}
