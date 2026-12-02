"""Source-only fallback for explicit overlays and unassigned OCR observations.

The existing topology validator is unchanged. Ordinary valid inputs are returned
exactly as before. No score, rendered model output, or page identifier is read.
"""
from copy import deepcopy
import math
from pathlib import Path

from viewport_v2.dsl import groups_native, digest
from viewport_v4.common import read, sha
from viewport_v4.topology import adapt, flow, assign
from viewport_v4.live import ocr_evidence


def box(item):
    b = item['boundingBox']
    return [b[k] for k in ('x1', 'y1', 'x2', 'y2')]


def intersection(a, b):
    return max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))


def checked(b, size):
    assert len(b) == 4 and all(type(x) in (int, float) and math.isfinite(x) for x in b), 'SOURCE_BOX_TYPE'
    assert 0 <= b[0] < b[2] <= size[0] and 0 <= b[1] < b[3] <= size[1], 'SOURCE_BOX_BOUNDS'
    return b


def coverage(entry):
    expected = {t['id'] for t in read(entry['review']['ocr_path'])['texts'] if t['content'].strip()}
    assigned = [r['source_ocr_id'] for rows in ocr_evidence(entry).values() for r in rows]
    assert len(assigned) == len(set(assigned)), 'DUPLICATE_OCR_ASSIGNMENT'
    assert expected <= set(assigned), 'SOURCE_OCR_OUTSIDE_ALL_GROUPS:' + str(sorted(expected-set(assigned)))
    return sorted(expected)


def explicit_role(group):
    name = group['name'].casefold()
    if 'floating' in name:
        return 'occluding'
    if 'decorative' in name and 'background' in name:
        return 'non_occluding'
    return None


def clusters(observations):
    """Join adjacent, horizontally intersecting unassigned OCR lines only."""
    remaining = list(observations)
    result = []
    while remaining:
        current = [remaining.pop(0)]
        while True:
            linked = []
            for row in remaining:
                b = row['box']
                for other in current:
                    a = other['box']
                    horizontal = min(a[2], b[2])-max(a[0], b[0]) > 0
                    gap = max(0, max(a[1], b[1])-min(a[3], b[3]))
                    if horizontal and gap <= max(a[3]-a[1], b[3]-b[1]) / 2:
                        linked.append(row)
                        break
            if not linked:
                break
            current.extend(linked)
            remaining = [r for r in remaining if r not in linked]
        result.append(current)
    return result


def prepare(receipt, ocr_path, final_path, original_path, expanded_path):
    size, canvas = receipt['native_content_size'], receipt['canvas']
    final, original, expanded = [read(p) for p in (final_path, original_path, expanded_path)]
    assert final and len({g['name'] for g in final}) == len(final), 'SOURCE_GROUP_NAMES_AMBIGUOUS'
    for g in final:
        checked(box(g), size)
    pre = dict(groups=groups_native(final, size, canvas), native_size=size, canvas=canvas, valid=True)
    entry = dict(receipt=deepcopy(receipt), review=dict(ocr_path=str(ocr_path), ocr_sha256=sha(ocr_path), source_only=True))
    try:
        entry['preflight'] = adapt(pre, {})
        ids = coverage(entry)
        return entry, dict(changed=False, original_valid=True, source_ocr_ids=ids, preflight_sha256=digest(entry['preflight']))
    except (ValueError, AssertionError) as exc:
        original_error = str(exc)

    lookup = lambda rows: {g['name']: g for g in rows}
    raw, wide = lookup(original), lookup(expanded)
    assert len(raw) == len(original) and len(wide) == len(expanded), 'SOURCE_STAGE_NAMES_AMBIGUOUS'
    corrected = deepcopy(final)
    corrections = []
    # Only reverse the upstream full-row expansion for explicitly floating groups.
    # If final review changed a box again, that reviewed box remains authoritative.
    for i, g in enumerate(final):
        if explicit_role(g) != 'occluding' or g['name'] not in raw or g['name'] not in wide:
            continue
        old, narrow = box(g), checked(box(raw[g['name']]), size)
        if old == box(wide[g['name']]) and old != narrow:
            assert old[0] <= narrow[0] < narrow[2] <= old[2] and old[1] == narrow[1] and old[3] == narrow[3], 'NOT_HORIZONTAL_EXPANSION'
            corrected[i]['boundingBox'] = dict(zip(('x1','y1','x2','y2'), narrow))
            corrections.append(dict(id=f'g{i+1:02d}', old_native_core=old, new_native_core=narrow,
                                    basis='restore saved pre-expansion floating core; no content removed'))

    texts = read(ocr_path)['texts']
    assert len({t['id'] for t in texts}) == len(texts), 'DUPLICATE_SOURCE_OCR_ID'
    orphan = []
    for t in texts:
        if not t['content'].strip():
            continue
        b = checked([t['column_min'], t['row_min'], t['column_max'], t['row_max']], size)
        if not any(intersection(b, box(g)) > 0 for g in corrected):
            orphan.append(dict(id=t['id'], box=b, text=t['content']))
    residual = []
    for observations in clusters(orphan):
        b = [min(o['box'][0] for o in observations), min(o['box'][1] for o in observations),
             max(o['box'][2] for o in observations), max(o['box'][3] for o in observations)]
        ids = sorted(o['id'] for o in observations)
        g = dict(name='Unassigned source observations ' + ','.join(map(str, ids)),
                 explanation='Visible source observations omitted by functional grouping. Preserve source positions and controls; OCR may recognize an icon as text, so the source image is authoritative. OCR IDs: ' + str(ids),
                 boundingBox=dict(zip(('x1','y1','x2','y2'), b)))
        final.append(g)
        corrected.append(deepcopy(g))
        residual.append(dict(source_ocr_ids=ids, native_core=b))

    pre['groups'] = groups_native(final, size, canvas)
    effective = groups_native(corrected, size, canvas)
    for g in effective:
        g['core_box'] = g['box']
        g['native_core_box'] = g['native_box']
    layers = {}
    corrected_by_name = lookup(corrected)
    for g in effective:
        native = corrected_by_name[g['name']]
        role = explicit_role(native)
        if role and any(other['id'] != g['id'] and intersection(g['core_box'], other['core_box']) > 0 for other in effective):
            layers[g['id']] = role
    ordinary = [g for g in effective if g['id'] not in layers]
    assert ordinary, 'NO_FLOW_SOURCE_GROUP'
    tree = flow(ordinary)  # Any untyped overlap is still rejected here.
    table = {g['id']: g for g in effective}
    assign(tree, [0, 0, *canvas], table)
    relations = []
    for ident, role in layers.items():
        targets = [g['id'] for g in ordinary if intersection(table[ident]['core_box'], g['box']) > 0]
        assert targets, 'EXPLICIT_LAYER_WITHOUT_TARGET'
        relations.append(dict(id=ident, relation=role, targets=targets))
    review = dict(source_only=True, policy='explicit-source-overlay-and-residual-observation-v21',
                  evidence={str(Path(p)): sha(p) for p in (final_path, original_path, expanded_path, ocr_path)},
                  core_corrections=corrections, layers=relations, residual_observations=residual,
                  no_score_inputs=True, no_group_or_observation_deleted=True)
    entry['preflight'] = adapt(pre, review)
    ids = coverage(entry)
    assert len(entry['preflight']['groups']) == len(read(final_path)) + len(residual)
    proof = dict(changed=True, original_valid=False, original_error=original_error,
                 source_review=review, source_ocr_ids=ids, original_group_count=len(read(final_path)),
                 final_group_count=len(entry['preflight']['groups']), preflight_sha256=digest(entry['preflight']))
    return entry, proof
