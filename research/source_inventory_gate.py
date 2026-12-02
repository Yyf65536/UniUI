"""Reconcile an interior source label omitted under a partial-card assertion.

This is a bounded perception repair gate, NOT a general completeness score or
an automatic text insertion rule. It never sees the generated image, metric or
art code. The initial conflict requires agreement among an independent source
witness, a complete high-confidence OCR row, unique source-group ownership and
the model's own card description. Previously challenged omissions persist if
the next response merely erases its clipping description.
"""
from copy import deepcopy
import json
import re

from source_ocr_grounding import normal
from source_text_coverage import source_coverage


_PARTIAL = re.compile(r'\b(?:partially visible|(?:top|bottom|left|right) clipped|'
                      r'clipped by (?:the )?group|outside (?:the )?crop)\b|'
                      r'(?:顶部|底部|左侧|右侧)被裁|被分组边界裁切', re.I)
_NEGATED = re.compile(r'\b(?:not|never)\s+(?:\w+\s+){0,2}(?:clipped|cropped|partially)|未被裁|没有被裁', re.I)


def _inside(inner, outer, margin=1):
    x, y, w, h = inner
    a, b, c, d = outer
    return x >= a+margin and y >= b+margin and x+w <= a+c-margin and y+h <= b+d-margin


def validate_source_inventory(children, parent, ocr, items, canvas, evidence,
                              previous_audit=None):
    """Return repair errors plus evidence; inputs remain unchanged.

    General omissions, low-confidence OCR, photo/art text, partial source rows,
    foreign/ambiguous ownership and uncertain existing declarations abstain.
    Only the original validated source conflict survives a retry; it cannot
    migrate to another group or be created from a rewritten model description.
    """
    group = deepcopy(parent)
    group['children'] = deepcopy(children)
    coverage = source_coverage({'children': [group]}, items, ocr, canvas)
    gx, gy = parent['style']['offset']
    bounds = [gx, gy, parent['style']['width'], parent['style']['height']]
    owned = {a['id'].removeprefix('native_ocr::'): a for a in
             evidence.get('supplemental_source_text', {}).get('owned_text_occurrences', [])}
    by_id = {item['id']: item for item in items}
    pending = {}
    if previous_audit is not None:
        if (previous_audit.get('schema') != 'source-inventory-gate-v1'
                or previous_audit.get('group') != parent['id']):
            raise RuntimeError('SOURCE_INVENTORY_PREVIOUS_GROUP_MISMATCH')
        pending = {issue['witness']: issue for issue in previous_audit['conflicts']}
    conflicts, abstentions, resolved = [], [], []
    for event in coverage['events']:
        item = by_id[event['witness']]
        was_pending = pending.get(item['id'])
        if event['action'] == 'already_declared' and not event.get('duplicate_ownership'):
            if was_pending:
                resolved.append({'witness': item['id'], 'text': item['text'],
                                 'reason': 'explicit_source_occurrence_covered_once',
                                 'owners': event['owners']})
            continue
        if event['action'] != 'missing_candidate' and not was_pending:
            continue
        occurrence = event.get('source_occurrence')
        atom = owned.get(occurrence['row_id']) if occurrence else None
        if (item.get('confidence') != 'high' or not occurrence or atom is None
                or atom.get('owner_group') != parent['id']
                or occurrence['confidence'] < .9
                or normal(occurrence['recognized_line']) != normal(item['text'])
                or occurrence['normalized_range'] != [0, len(normal(item['text']))]
                or not _inside(occurrence['source_box'], bounds)):
            if was_pending:
                # Source state must not silently change during a retry. The
                # binding wrapper checks hashes; this also checks ownership.
                raise RuntimeError('SOURCE_INVENTORY_PENDING_EVIDENCE_CHANGED')
            abstentions.append({'witness': item['id'], 'reason': 'no_complete_confident_owned_interior_source_row'})
            continue
        if was_pending:
            if was_pending['source_occurrence'] != occurrence or was_pending['text'] != item['text']:
                raise RuntimeError('SOURCE_INVENTORY_PENDING_OCCURRENCE_CHANGED')
            conflicts.append(dict(deepcopy(was_pending),
                                  current_coverage=event['action'],
                                  reason='previous_source_conflict_not_explicitly_resolved'))
            continue
        cards = []
        for node in children:
            desc = node.get('description', '')
            if (node.get('type') != 'card' or not isinstance(desc, str)
                    or not _PARTIAL.search(desc) or _NEGATED.search(desc)
                    or normal(item['text']) not in normal(desc)
                    or node.get('properties', {}).get('text')):
                continue
            s = node['style']
            box = [gx+s['offset'][0], gy+s['offset'][1], s['width'], s['height']]
            if _inside(occurrence['source_box'], box):
                cards.append({'node': node['id'], 'description': desc, 'global_box': box})
        if len(cards) != 1:
            abstentions.append({'witness': item['id'], 'reason': 'no_unique_partial_card_literal_conflict',
                                'card_candidates': len(cards)})
            continue
        conflicts.append({'witness': item['id'], 'text': item['text'],
                          'source_occurrence': occurrence, 'card_assertion': cards[0],
                          'reason': 'interior_source_label_only_in_partial_card_description',
                          'current_coverage': event['action']})
    unresolved = set(pending) - {c['witness'] for c in conflicts} - {c['witness'] for c in resolved}
    if unresolved:
        raise RuntimeError('SOURCE_INVENTORY_PENDING_WITNESS_LOST')
    errors = [
        'SOURCE_CONTENT_OMISSION_CONFLICT:' + json.dumps({
            'group': parent['id'], 'literal': c['text'],
            'source_box_canvas_xywh': c['source_occurrence']['source_box'],
            'card': c['card_assertion']['node'],
            'instruction': 'The complete source label lies inside this group and the card, but only the partial-card description represents it. Recheck the clean source, add or reconcile one explicit UI text owner using the same source evidence, and keep the card/background and other content. Remove this label from artwork responsibility to avoid a duplicate. Merely deleting the clipping description is not a repair. Do not treat unrelated photo text as UI, invent content, shrink the parent or change the coordinate contract.'
        }, ensure_ascii=False) for c in conflicts
    ]
    return errors, {
        'schema': 'source-inventory-gate-v1', 'group': parent['id'],
        'conflicts': conflicts, 'resolved': resolved, 'abstentions': abstentions,
        'source_coverage': coverage,
        'scope': 'Source-only, occurrence-specific bounded repair request. No automatic insertion or proof that opaque art is missing. The contract requires explicit ownership of this already-described UI label. No new retry allowance or quality/recall claim.'
    }
