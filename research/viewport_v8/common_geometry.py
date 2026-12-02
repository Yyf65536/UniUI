"""Source/DOM checks shared by direct RN and compiled DSL, no fake DSL.

This measures observed instrumented elements. Code-inventory and content
coverage checks are additional mandatory gates, not implied by geometry.
"""
from collections import Counter
from .text_alignment import compare


def outside(box, region, tolerance=1):
    return any(box[i] < region[i] - tolerance for i in (0, 1)) or any(
        box[i] > region[i] + tolerance for i in (2, 3))


def evaluate(entry, render, expected_ids=None):
    groups = {g['id']: g['box'] for g in entry['preflight']['groups']}
    viewport = [0, 0] + entry['preflight']['canvas']
    diagnostics = render['diagnostics']
    geometry = diagnostics['dslGeometry']
    fragments = diagnostics['dslTextFragments']
    counts = Counter(g['id'] for g in geometry)
    errors = []
    def error(code, **detail):
        errors.append(dict(code=code, **detail))
    if render.get('typechecked') is not True:
        error('TYPECHECK_NOT_CONFIRMED')
    if render.get('pageErrors'):
        error('RENDER_RUNTIME_ERROR', errors=render['pageErrors'])
    for ident, count in counts.items():
        if count != 1:
            error('DUPLICATE_INSTRUMENTATION_ID', node=ident, count=count)
    for gid in groups:
        if not counts[gid]:
            error('MISSING_SOURCE_GROUP', group=gid)
        if not any(g['id'].startswith(gid + '__') for g in geometry):
            error('MISSING_GROUP_CONTENT_INSTRUMENTATION', group=gid)
    if expected_ids is not None:
        for ident in sorted(set(expected_ids) - counts.keys()):
            error('MISSING_CODE_NODE', node=ident)
    for node in geometry:
        ident = node['id']; gid = ident.split('__', 1)[0]; box = node['box']
        if gid not in groups:
            error('UNKNOWN_SOURCE_GROUP', node=ident)
            continue
        region = groups[gid]
        if outside(box, viewport):
            error('NODE_OUTSIDE_VIEWPORT', node=ident, group=gid, actual_box=box)
        if outside(box, region):
            error('NODE_OUTSIDE_OWNERSHIP', node=ident, group=gid, actual_box=box, expected_region=region)
        if ident == gid and any(abs(a-b) > 1 for a,b in zip(box, region)):
            error('GROUP_BOX_MISMATCH', group=gid, actual_box=box, expected_region=region)
        # Computed overflow alone is not an authored clipping instruction:
        # native input/textarea defaults can be hidden. Check actual glyph
        # clipping below; explicit forbidden styles belong to the code audit.
    for fragment in fragments:
        ident = fragment['id']; gid = ident.split('__', 1)[0]
        if gid not in groups:
            error('UNOWNED_TEXT_FRAGMENT', node=ident)
            continue
        for line in fragment['lineBoxes']:
            if outside(line, groups[gid]):
                error('GLYPH_OUTSIDE_OWNERSHIP', node=ident, group=gid,
                      actual_line_box=line, expected_region=groups[gid])
            for clip in fragment.get('clips', []):
                b = clip['box']
                x = clip['overflowX'] != 'visible' and (line[0] < b[0]-1 or line[2] > b[2]+1)
                y = clip['overflowY'] != 'visible' and (line[1] < b[1]-1 or line[3] > b[3]+1)
                if x or y:
                    error('GLYPH_CLIPPED', node=ident, group=gid, actual_line_box=line, clip=clip)
    # Preserve the strict non-occluding text-ink rule in both arms.
    for layer in entry['preflight']['topology']['layers']:
        if layer['relation'] != 'non_occluding':
            continue
        gid = layer['node']['id']; targets = set(layer['targets'])
        foreground = [(f['id'], b) for f in fragments if f['id'].split('__',1)[0] == gid for b in f['lineBoxes']]
        background = [(f['id'], b) for f in fragments if f['id'].split('__',1)[0] in targets for b in f['lineBoxes']]
        for aid, a in foreground:
            for bid, b in background:
                area = max(0, min(a[2],b[2])-max(a[0],b[0])) * max(0, min(a[3],b[3])-max(a[1],b[1]))
                if area > 1:
                    error('UNEXPECTED_INK_OCCLUSION', node=aid, other_node=bid, group=gid, boxes=[a,b])
    return {'geometry_pass': not errors, 'issues': errors, 'tolerance_px': 1,
            'source_text_positions': compare(entry, render), 'layout_success': None,
            'code_inventory_checked': expected_ids is not None,
            'limits': ['Instrumented DOM only: static ID coverage and all content/control bindings are required separately',
                       'No claim of visual quality, control behavior, source completeness or native-device validation',
                       'Non-occluding fill absence needs separate source-code/style audit'],
            'canonical_dsl_constructed_for_direct_rn': False}
