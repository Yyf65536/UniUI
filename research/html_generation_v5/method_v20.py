"""Generate standard surface borders and source-supported tight text line boxes."""
from .method_v11 import build as previous_build, decode as previous_decode
from .method_v11 import enable_typography as previous_enable
from .surface_contract_v20 import enable as enable_contract

GUIDE = '''
SHARED SURFACE AND TEXT-LINE CONTRACT:
Rows, cards, input borders and navigation boundaries may use borderTopWidth, borderRightWidth, borderBottomWidth and borderLeftWidth with their corresponding border colors. A width/color applies to that side only. BorderWidth/borderColor still apply to all sides; explicit sides override them. The four individual corner radii are supported as well as borderRadius. Use these actual component boundaries instead of inserting extra separator children into a measured row and accidentally consuming text width. Border widths count inside the border-box width; preserve usable column width after subtracting the appropriate sides and padding.
Text lineHeight is a positive source baseline interval. It may be smaller than fontSize for a source-supported tight heading or line box; the compiler preserves that value exactly. This does not allow hidden overflow, clipping, or omitted content. Do not compress body paragraphs to compensate for a wrong column width or misplaced ancestor. For repeated lines, match the source baselines and keep enough total paragraph height. Inputs and icon glyphs retain lineHeight>=fontSize. Spacing/margins remain nonnegative; no per-leaf absolute positioning. These properties have direct HTML and RN style mappings, not post-render replacements.
'''


def enable_typography():
    previous_enable();enable_contract()


def build(model,case,group,arm,repair=None,preview=None):
    enable_typography()
    body,bindings,shallow=previous_build(model,case,group,arm,repair,preview)
    if arm=='dsl':
        first=body['input'][0]['content'][0];head,shared=first['text'].split('SHARED_SOURCE_EVIDENCE=',1)
        head=head.replace('Text lineHeight must be at least fontSize.',
                          'Text lineHeight must be positive; input/icon lineHeight must be at least fontSize.')
        first['text']=head+GUIDE+'\nSHARED_SOURCE_EVIDENCE='+shared
    return body,bindings,shallow


def decode(text,body,case,group,shallow,arm):
    enable_typography()
    value,report=previous_decode(text,body,case,group,shallow,arm)
    if arm=='dsl':report['canonical_contract']='v20_surface_and_positive_text_line_boxes'
    return value,report
