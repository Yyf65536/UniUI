"""Fail-closed literal source edits for bounded feedback outputs; no fuzzy matching."""
import hashlib


def apply_exact_edits(source, response, max_edits=24, max_changed_characters=6000):
    if not isinstance(response, dict) or set(response) != {'source_sha256', 'edits'}:
        raise ValueError('EDIT_SCHEMA: expected source_sha256 and edits')
    digest = hashlib.sha256(source.encode('utf-8')).hexdigest()
    if response['source_sha256'] != digest:
        raise ValueError('EDIT_STALE_SOURCE')
    edits = response['edits']
    if not isinstance(edits, list) or len(edits) > max_edits:
        raise ValueError('EDIT_COUNT_LIMIT')
    spans = []
    total = 0
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {'old', 'new'}:
            raise ValueError('EDIT_SCHEMA: each edit requires old and new strings')
        old, new = edit['old'], edit['new']
        if not isinstance(old, str) or not isinstance(new, str) or not old:
            raise ValueError('EDIT_EMPTY_OR_NONSTRING')
        if source.count(old) != 1:
            raise ValueError('EDIT_NONUNIQUE_OR_MISSING_ANCHOR')
        start = source.index(old)
        spans.append((start, start + len(old), new))
        total += len(old) + len(new)
    if total > max_changed_characters:
        raise ValueError('EDIT_CHARACTER_LIMIT')
    spans.sort()
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        raise ValueError('EDIT_OVERLAP')
    # Validate every anchor in the ORIGINAL source before applying any change.
    result = source
    for start, end, new in reversed(spans):
        result = result[:start] + new + result[end:]
    return result
