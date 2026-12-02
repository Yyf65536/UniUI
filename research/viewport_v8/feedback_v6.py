"""Prospective v5 plus source-bound vertical spacing; never a live-study patch.

The suffix consumes the actual final v5 capture. Only container margins may
change; emitting and strictly evaluating the resulting DSL is mandatory.
"""
from pathlib import Path
from viewport_v4.common import read, save, sha
from .feedback_v5 import replay as replay_v5, protected
from .source_vertical_spacing_v1 import repair


def replay(source, dest, entry, *, emit):
    source, dest = Path(source), Path(dest)
    dest.mkdir(parents=True, exist_ok=False)
    final, _ = replay_v5(source, dest/'prefix', entry, emit=emit)
    names = ('local.json', 'shallow.json', 'STRONG_GATE.json', 'render/GeneratedScreen.json')
    bindings = {str(final/name): sha(final/name) for name in names}
    original = read(final/'local.json')
    capture, gate = read(final/'render/GeneratedScreen.json'), read(final/'STRONG_GATE.json')
    revised, proof = repair(original, entry, capture, gate)
    assert protected(revised) == protected(read(source/'local.json')), 'CONTENT_TREE_OR_LEAF_STYLE_CHANGED'
    assert bool(proof['changes']) == (original != revised), 'UNRECORDED_OR_NOOP_MUTATION'
    save(dest/'source_vertical_spacing.json', proof)
    before = final
    if proof['changes']:
        final = dest/'source_vertical_spacing'
        emit(final, read(before/'shallow.json'), revised, entry)
        assert read(final/'local.json') == revised, 'EMITTER_DSL_MISMATCH'
    assert all(sha(p) == h for p, h in bindings.items()), 'MEASUREMENT_INPUT_MUTATED'
    result = read(final/'STRONG_GATE.json')
    prefix = read(dest/'prefix/RESULT.json')
    save(dest/'RESULT.json', {
        'final_folder': str(final), 'geometry': result,
        'steps': prefix['steps'] + [{'kind': 'source_vertical_spacing',
            'measurement_input': str(before),
            'measurement_sha256': bindings[str(before/'render/GeneratedScreen.json')],
            'changes': proof['changes'], 'issues_after': len(result['issues']), 'output': str(final)}],
        'inputs': bindings, 'new_api_calls': 0, 'first_generation': False,
        'not_in_frozen_study': True, 'visual_acceptance': None,
        'all_content_tree_and_leaf_styles_preserved': True,
        'selection': 'fixed six-stage sequence; no score or success-based selection',
        'unresolved_issues_retained': True, 'whole_group_spacing_multiplier': False})
    return final, result
