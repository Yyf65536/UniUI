"""Source-only abstention on invalid UIED localization hints, not DSL repair."""
import math

CONTRACT = 'bounded_detector_boxes_v1'
# The existing local DSL containment gate permits at most two pixels overflow.
# This does not change that gate or imply that a detector box is a widget box.
TOLERANCE = 2


def finite_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def abstain_detector_boxes(value, parent):
    """Modify ONLY an already detached model view; preserve raw source evidence.

    Text, classes, IDs, order and independent OCR/ownership observations remain.
    A rejected UIED xyxy hint is removed, never clamped, cropped or relocated.
    The generator must re-estimate the geometry from the clean source images.
    """
    width, height = (parent['style'].get(k) for k in ('width', 'height'))
    if not all(finite_number(v) and v > 0 for v in (width, height)):
        raise ValueError('DETECTOR_GEOMETRY_OWNER_SIZE_REQUIRED')
    atoms = value.get('atoms', [])
    if not isinstance(atoms, list) or any(not isinstance(a, dict) for a in atoms):
        raise ValueError('DETECTOR_GEOMETRY_ATOMS_REQUIRED')
    abstained = []
    for index, atom in enumerate(atoms):
        box = atom.get('group_relative_box')
        if (not isinstance(box, list) or len(box) != 4 or
                not all(finite_number(v) for v in box)):
            reason = 'missing_or_malformed_detector_box'
        elif box[2] <= box[0] or box[3] <= box[1]:
            reason = 'nonpositive_detector_extent'
        elif (box[0] < -TOLERANCE or box[1] < -TOLERANCE or
              box[2] > width + TOLERANCE or box[3] > height + TOLERANCE):
            reason = 'detector_box_exceeds_owned_group_tolerance'
        else:
            continue
        atom.pop('group_relative_box', None)
        atom['geometry_status'] = reason
        abstained.append({'atom_index': index, 'id': atom.get('id'), 'reason': reason})
    value['detector_geometry_policy'] = {
        'contract': CONTRACT, 'group_size': [width, height],
        'hint_containment_tolerance_px': TOLERANCE, 'abstained': abstained,
        'instructions': ('UIED boxes are approximate localization hints, NOT output targets. '
            'For atoms with geometry_status, use the clean canonical crop and independent native OCR '
            'to estimate geometry. Retain every owned visible text/control. Do not omit an atom '
            'because its detector geometry abstained. Do not copy native-pixel coordinates. '
            'Raw detector boxes remain in the evidence archive; no DSL coordinate was moved or clamped.')}
    return value
