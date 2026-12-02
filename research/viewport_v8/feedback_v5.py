"""Prospective cause-specific feedback, never the frozen formal-study path.

Each stage receives fresh rendered measurements. There is no whole-group
spacing multiplier, score search, retry loop, or success-dependent reroll.
The caller must supply an isolated, strictly validating renderer.
"""
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import read, save, sha
from .margin_box_v1 import repair as margin_box
from .minimum_tracks import allocate
from .wrapping_spacing import repair as wrapping
from .source_tracks import repair as gutters
from .source_blank_tracks import repair as blank_tracks


def protected(local):
    """All semantics/tree structure and all leaf styles remain exact."""
    result = deepcopy(local)
    def walk(node):
        if node.get('children'):
            node.pop('style', None)
        for child in node.get('children', []):
            walk(child)
    for group in result['locals']:
        walk(group['root'])
    return result


def replay(source, dest, entry, *, emit):
    source, dest = Path(source), Path(dest)
    dest.mkdir(parents=True, exist_ok=False)
    names = ['local.json', 'shallow.json', 'STRONG_GATE.json', 'render/GeneratedScreen.json']
    binding = {str(source / n): sha(source / n) for n in names}
    save(dest / 'INPUT_BINDING.json', binding)
    shallow, original = read(source / 'shallow.json'), read(source / 'local.json')
    local = deepcopy(original)
    final, steps = source, []
    for name in ('margin_box', 'wrapping', 'minimum_tracks', 'source_gutters', 'blank_tracks'):
        capture = read(final / 'render/GeneratedScreen.json')
        gate = read(final / 'STRONG_GATE.json')
        if name == 'margin_box':
            revised, proof = margin_box(local, entry, capture)
        elif name == 'wrapping':
            revised, proof = wrapping(local, entry, capture, gate)
        elif name == 'minimum_tracks':
            revised, changes = deepcopy(local), []
            bad = {e.get('group') for e in gate['issues']}
            for item in revised['locals']:
                if item['group_id'] in bad:
                    item['root'], delta = allocate(item['root'], capture['diagnostics'])
                    changes.extend(dict(c, group=item['group_id']) for c in delta)
            proof = {'changes': changes}
        elif name == 'source_gutters':
            revised, proof = gutters(shallow, local, entry, capture['diagnostics'])
        else:
            revised, proof = blank_tracks(local, entry, capture, gate)
        assert protected(revised) == protected(original), 'CONTENT_TREE_OR_LEAF_STYLE_CHANGED'
        assert bool(proof['changes']) == (revised != local), 'UNRECORDED_OR_NOOP_MUTATION'
        save(dest / (name + '.json'), proof)
        before = final
        if proof['changes']:
            final = dest / name
            emit(final, shallow, revised, entry)
            local = revised
        result = read(final / 'STRONG_GATE.json')
        steps.append({'kind': name, 'measurement_input': str(before),
                      'measurement_sha256': sha(before / 'render/GeneratedScreen.json'),
                      'changes': proof['changes'], 'issues_after': len(result['issues']),
                      'output': str(final)})
    assert all(sha(p) == h for p, h in binding.items())
    result = read(final / 'STRONG_GATE.json')
    save(dest / 'RESULT.json', {'final_folder': str(final), 'geometry': result, 'steps': steps,
         'new_api_calls': 0, 'whole_group_spacing_multiplier': False,
         'selection': 'fixed five-stage sequence; no image metrics or success-based branch selection',
         'all_content_tree_and_leaf_styles_preserved': True,
         'unresolved_issues_retained': True, 'not_in_frozen_study': True,
         'visual_acceptance': None, 'first_generation': False})
    return final, result
