"""Source-first occurrence selection; generated leaf geometry is not evidence."""
from copy import deepcopy
import math

from .group_checkpoints import digest

CONTRACT = 'source_full_line_identity_v1'
REPEAT_GUARD_CONTRACT = 'source_independent_repeat_veto_v1'
CONTRACTS = (CONTRACT, REPEAT_GUARD_CONTRACT)


def validate_config(config):
    flag = config.get('source_occurrence_identity_contract')
    if flag not in (None, *CONTRACTS):
        raise ValueError('UNKNOWN_SOURCE_OCCURRENCE_IDENTITY_CONTRACT')
    if flag and any(config.get(k) != v for k, v in {
        'source_pipeline_revision': 'source_execution_v6',
        'grouping_mode': 'grounded_v1',
        'source_span_phase_contract': 'source_span_before_control_v1',
        'source_control_role_contract': 'source_prefit_label_responsibility_v1',
    }.items()):
        raise ValueError('SOURCE_IDENTITY_REQUIRES_BOUND_PREFIT_SPAN_PIPELINE')
    return flag


def select(literal, allowed_box, ocr, canvas, source_items):
    """Bind literal to one source row/range BEFORE any font/leaf-position fit.

    Prefer a unique complete OWNED row, but only with independently colocated
    source evidence. Duplicate complete rows abstain even if the DSL is nearby.
    If no owned complete row exists, one independently supported character span
    is allowed (e.g. genuine mixed-color fragments). No generated box/score input.
    """
    from source_ocr_grounding import normal, occurrences, valid_box
    if (not isinstance(literal, str) or not valid_box(allowed_box)
            or len(canvas) != 2 or any(not isinstance(n, (int, float))
                or isinstance(n, bool) or not math.isfinite(n) or n <= 0 for n in canvas)
            or not isinstance(source_items, list)):
        raise ValueError('SOURCE_IDENTITY_INPUT_SCHEMA')
    x, y, w, h = allowed_box
    matches = [m for m in occurrences(ocr, literal, canvas)
        if x <= m['source_box'][0]+m['source_box'][2]/2 <= x+w
        and y <= m['source_box'][1]+m['source_box'][3]/2 <= y+h]
    complete = [m for m in matches if normal(m['recognized_line']) == normal(literal)
        and m['normalized_range'] == [0, len(normal(literal))]]
    witnesses = []
    for item in source_items:
        size = item.get('fontSize'); box = item.get('box')
        if (item.get('confidence') != 'high' or not isinstance(item.get('text'), str)
                or not valid_box(box) or not isinstance(size, (int, float))
                or isinstance(size, bool) or not math.isfinite(size) or size <= 0):
            continue
        if normal(literal) not in normal(item['text']):continue
        # This location is an INDEPENDENT source read, not a generated DSL box.
        candidates = [m for m in occurrences(ocr, item['text'], canvas)
            if abs(m['source_box'][0]+m['source_box'][2]/2-box[0]-box[2]/2)
                <= max(24, box[2]*.5, 2*size)
            and abs(m['source_box'][1]+m['source_box'][3]/2-box[1]-box[3]/2)
                <= max(16, 2*size)]
        whole = [m for m in candidates if normal(m['recognized_line']) == normal(item['text'])]
        candidates = whole if whole else candidates
        if len(candidates) == 1:
            witnesses.append({'id': item['id'], 'occurrence': candidates[0]})

    def support(m):
        return [q for q in witnesses if q['occurrence']['row_id'] == m['row_id']
            and q['occurrence']['normalized_range'][0] <= m['normalized_range'][0]
            and m['normalized_range'][1] <= q['occurrence']['normalized_range'][1]]

    selected = None
    if len(complete) > 1:
        reason = 'ambiguous_complete_owned_rows'
    elif complete:
        if support(complete[0]):
            selected = complete[0]; reason = 'unique_complete_owned_row_with_source_support'
        else:
            reason = 'complete_owned_row_without_independent_support'
    else:
        supported = [m for m in matches if support(m)]
        if len(supported) == 1:
            selected = supported[0]; reason = 'unique_supported_source_character_span'
        else:
            reason = 'no_unique_supported_source_character_span'
    proof = {'schema': CONTRACT, 'literal': literal, 'allowed_box': list(allowed_box),
        'canvas': list(canvas), 'ocr_sha256': digest(ocr), 'source_items_sha256': digest(source_items),
        'owned_candidates': matches, 'complete_owned_rows': complete,
        'source_witnesses': witnesses, 'selected': deepcopy(selected), 'reason': reason,
        'policy': 'No generated position, output or score selects identity. Native OCR >=.5 '
            'and high independently colocated source reading; geometry approximate, not '
            'human truth. Duplicate full rows abstain; genuine supported fragments remain. '
            'Owner by source-group center, not a proof of complete visible glyph extent.'}
    proof['binding_sha256'] = digest(proof)
    return deepcopy(selected), proof


def select_for_contract(contract, literal, allowed_box, ocr, canvas, source_items):
    """Explicit revision dispatch; never silently change a frozen v1 proof."""
    if contract == CONTRACT:
        return select(literal, allowed_box, ocr, canvas, source_items)
    if contract == REPEAT_GUARD_CONTRACT:
        from source_repeat_identity_guard import select_guarded
        return select_guarded(literal, allowed_box, ocr, canvas, source_items)
    raise ValueError('UNKNOWN_SOURCE_OCCURRENCE_IDENTITY_CONTRACT')


def proof_inputs(proof):
    if not isinstance(proof, dict) or proof.get('schema') not in CONTRACTS:
        raise ValueError('SOURCE_IDENTITY_PROOF_SCHEMA')
    return proof['legacy'] if proof['schema'] == REPEAT_GUARD_CONTRACT else proof


def validate_proof(proof, ocr, canvas, source_items):
    if isinstance(proof, dict) and proof.get('schema') == REPEAT_GUARD_CONTRACT:
        from source_repeat_identity_guard import validate_proof as validate_repeat_proof
        return validate_repeat_proof(proof, ocr, canvas, source_items)
    if not isinstance(proof, dict) or proof.get('schema') != CONTRACT:
        raise ValueError('SOURCE_IDENTITY_PROOF_SCHEMA')
    _, expected = select(proof['literal'], proof['allowed_box'], ocr, canvas, source_items)
    if proof != expected:
        raise ValueError('SOURCE_IDENTITY_PROOF_DRIFT')
