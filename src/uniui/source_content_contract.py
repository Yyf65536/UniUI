"""Source-only ownership context for a new, opt-in perception revision.

Use exactly the owner ordering of grouping.local_evidence. Visibility does not
grant ownership; OCR is fallible and region boxes are not opaque masks. This
module never deletes generated content or reads a generated screenshot/score.
"""
from .grouping import area, box_values, contains_center, intersection


def ownership_context(group, groups, atoms):
    box = box_values(group['boundingBox'])
    foreign, ambiguous = [], []
    for atom in atoms:
        rect = atom['canvas_box']
        if area(rect) <= 0 or intersection(box, rect) <= 0:
            continue
        owners = [(g, intersection(box_values(g['boundingBox']), rect) / area(rect))
                  for g in groups if contains_center(box_values(g['boundingBox']), rect)]
        owners.sort(key=lambda pair: (pair[0]['layer'] == 'overlay', pair[1],
                                     -area(box_values(pair[0]['boundingBox']))), reverse=True)
        if not owners:
            ambiguous.append({'atom_id': atom['id'], 'reason': 'no_owner'})
            continue
        owner, fraction = owners[0]
        if fraction < .5:
            ambiguous.append({'atom_id': atom['id'], 'reason': 'large_cross_region_detection'})
            continue
        if owner['id'] != group['id']:
            foreign.append({'atom_id': atom['id'], 'owner_group': owner['id'],
                            'class': atom.get('class'), 'text': atom.get('text', ''),
                            'group_relative_box': [rect[0]-box[0], rect[1]-box[1],
                                                   rect[2]-box[0], rect[3]-box[1]]})
    overlaps = []
    for other in groups:
        rect = box_values(other['boundingBox'])
        if other['id'] != group['id'] and intersection(box, rect) > 0:
            overlaps.append({'group_id': other['id'], 'layer': other['layer'],
                             'name': other.get('name', ''), 'role': other.get('explanation', ''),
                             'group_relative_box': [rect[0]-box[0], rect[1]-box[1],
                                                    rect[2]-box[0], rect[3]-box[1]]})
    return {'version': 'source_content_v1', 'group_id': group['id'], 'layer': group['layer'],
            'foreign_owned_visible_atoms': foreign, 'overlapping_groups': overlaps,
            'ambiguous_atoms': ambiguous,
            'limits': 'Occurrence/position ownership, not banned words or opaque-region masks. '
                      'No OCR entry does not mean no visible content; source pixels remain authoritative.'}
