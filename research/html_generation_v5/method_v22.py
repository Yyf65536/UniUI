"""Joint width/ink font hypotheses on the validated V20 shared style contract."""
from .method_v20 import build as previous_build, decode, enable_typography
from .method_v21 import GUIDE as INK_GUIDE

GUIDE='''
JOINT TYPOGRAPHY MEASUREMENTS:
Each font-table candidate now also provides painted glyph height at16px (column5), measured on this renderer using the same OCR text. The registry remains system, sans-serif, serif and monospace, but includes100/300 as well as400/600 weights. Different declared weights can resolve to the same physical face; do not assume every family has an ultralight face. These are candidate metrics, not a classifier or an instruction to choose a particular font.
When a source glyph-ink row exists, estimate a size from its ink height as16*source_ink_height/candidate_ink_height_at16. Check the resulting width against measured source ink and the usable paragraph/column width; use font shape, weight and source-supported tracking jointly. The width-fit size in column4 still uses the OCR box and can be too large. Resolve disagreement by inspecting the screenshot and OCR spelling, not by stretching, clipping or positioning individual lines. LineHeight allocates the paragraph line boxes separately; preserve source-supported baselines and complete content.
'''


def build(model,case,group,arm,repair=None,preview=None):
    body,bindings,shallow=previous_build(model,case,group,arm,repair,preview)
    first=body['input'][0]['content'][0];head,shared=first['text'].split('SHARED_SOURCE_EVIDENCE=',1)
    old='FONT TABLE: each candidate is [family, weight, measured single-line advance at16px, font size that matches the source OCR line width].'
    assert old in head
    head=head.replace(old,'FONT TABLE: each candidate is [family, weight, measured single-line advance at16px, font size that matches the source OCR line width, painted glyph height at16px].')
    first['text']=head+INK_GUIDE+GUIDE+'\nSHARED_SOURCE_EVIDENCE='+shared
    return body,bindings,shallow
