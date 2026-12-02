"""Opt-in source-identity guard. Never promotes low-confidence OCR or edits DSL.

Filtering out a weak second OCR occurrence must not make a different physical
occurrence uniquely identifiable. This conservative veto uses exact independent
source readings to expose that ambiguity, not generated positions or scores.
The frozen v1 selector and its historical proofs remain unchanged.
"""
from copy import deepcopy

from source_ocr_grounding import normal, occurrences, valid_box
from source_layer_ownership import colocated_evidence, overlap
from uniui.group_checkpoints import digest
from uniui.source_occurrence_identity import select as legacy_select

CONTRACT = 'source_independent_repeat_veto_v1'


def key(occurrence):
    return occurrence['row_id'], tuple(occurrence['normalized_range'])


def select_guarded(literal, allowed_box, ocr, canvas, source_items):
    selected, original = legacy_select(literal, allowed_box, ocr, canvas, source_items)
    x, y, w, h = allowed_box
    # Low confidence is permitted as counterevidence ONLY. The selected positive
    # occurrence always comes from the unchanged >=.5, independently supported v1.
    possible = [m for m in occurrences(ocr, literal, canvas, min_confidence=0)
                if m['confidence'] > 0
                and x <= m['source_box'][0] + m['source_box'][2]/2 <= x+w
                and y <= m['source_box'][1] + m['source_box'][3]/2 <= y+h]
    counterevidence = {}
    for item in source_items:
        if (item.get('confidence') != 'high' or not isinstance(item.get('text'), str)
                or normal(item['text']) != normal(literal) or not valid_box(item.get('box'))
                or not isinstance(item.get('fontSize'), (int, float)) or item['fontSize'] <= 0):
            continue
        matching = [m for m in possible if colocated_evidence(m['source_box'], item['box'], item['fontSize'])]
        if len(matching) != 1:
            continue
        match = matching[0]
        if selected and key(match) != key(selected) and overlap(match['source_box'], selected['source_box']) == 0:
            entry = counterevidence.setdefault(key(match), {'occurrence': match, 'witnesses': []})
            entry['witnesses'].append(item['id'])
    veto = selected is not None and bool(counterevidence)
    result = None if veto else deepcopy(selected)
    proof = {'schema': CONTRACT, 'legacy': original, 'selected': result,
             'source_witnesses': deepcopy(original['source_witnesses']),
             'counterevidence': list(counterevidence.values()),
             'reason': 'independent_exact_label_at_another_source_occurrence' if veto else original['reason'],
             'limits': 'Abstention only. No replacement source, low-confidence promotion, literal correction, '
                       'generated-position selection, deletion or human accuracy claim. Same-physical OCR '
                       'overlaps and ambiguous witness associations do not establish another instance.'}
    proof['binding_sha256'] = digest(proof)
    return result, proof


def validate_proof(proof, ocr, canvas, source_items):
    old = proof['legacy']
    _, expected = select_guarded(old['literal'], old['allowed_box'], ocr, canvas, source_items)
    if proof != expected:
        raise ValueError('SOURCE_REPEAT_GUARD_PROOF_DRIFT')
