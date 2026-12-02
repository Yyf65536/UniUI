"""Initial typography synthesis from shared source ink geometry on retained V11."""
from .method_v11 import build as previous_build, decode, enable_typography


GUIDE = '''
SOURCE GLYPH INK BEFORE GENERATION:
The layout ledger includes conservative source_glyph_ink rows keyed by existing OCR ID. ink_xyxy and ink_height describe painted glyphs, not the padded OCR rectangle, CSS text-box height, fontSize or lineHeight. Use these measured source dimensions together with the existing font-advance hypotheses and the screenshot to choose initial typography. Width-only font matching can inflate glyph height; do not enlarge a font merely to fill an OCR box. An unavailable or skipped ink row is unknown evidence, not an empty text line.
Preserve the containing column and full semantic paragraph. Allocate its line boxes separately from the observed ink; retain the source's spacing to neighboring sections. These measurements do not identify the exact font or a baseline, and must not be used as per-line absolute positions or as a reason to split paragraphs into separate OCR nodes. Prefer correcting the shared text style or parent allocation over positioning individual glyphs. The same evidence is supplied to both output representations.
'''


def build(model, case, group, arm, repair=None, preview=None):
    body, bindings, shallow = previous_build(model, case, group, arm, repair, preview)
    first = body['input'][0]['content'][0]
    head, shared = first['text'].split('SHARED_SOURCE_EVIDENCE=', 1)
    first['text'] = head + GUIDE + '\nSHARED_SOURCE_EVIDENCE=' + shared
    return body, bindings, shallow
