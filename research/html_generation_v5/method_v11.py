"""Unchanged v10 initial generation; precise source feedback on both arms."""
from .method_v10 import build as previous_build,decode,enable_typography

PRECISION = '''
SOURCE-BOUNDARY CORRECTION:
Prioritize closed source-border rectangles: their viewport edges have direct pixel evidence. A fractional ownership-frame origin can require a fractional local padding, e.g. a source edge200 minus frame origin37.5 requires162.5, not162 or163 (syntax example only). Repeated thin borders can shift a rendered pixel when their CSS box is only0.5px off. If several source rectangles have the same signed edge displacement, correct the common ancestor once. Keep already correct widths/heights and sibling gaps; do not add independent translations to every row.
Source flat-fill points are verified blank source background, including white panels. Restore their visible plane and bounds without painting over cards or text. The host can paint a closed canvas panel behind your group; an opaque local wrapper can still hide it. Keep a frame that crosses panel and surround transparent, or represent the bounded inner plane explicitly. Nested filled-region observations describe the inside of a card; do not change an already-correct outer border just to match an inner fill. Correct inner padding/sections separately.
Preserve existing content and hierarchy while resolving these measured constraints. Typography can change when supported by the source and text diagnostics; do not arbitrarily replace a working font merely to fix a border offset. Return the complete group payload.
'''


def build(model,case,group,arm,repair=None,preview=None):
    body,bindings,shallow=previous_build(model,case,group,arm,repair,preview)
    if repair is not None and 'source_geometry_deviations' in repair:
        body['input'][0]['content'].append(dict(type='input_text',text=PRECISION))
    return body,bindings,shallow
