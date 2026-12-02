"""Generation-stage content flow and text-line-box allocation.

This changes only the DSL instruction. Source evidence, Direct requests,
canonical acceptance, rendering and the physical-call cap remain identical.
"""
from .method_v9 import build as previous_build, decode, enable_typography


CONTENT_FLOW = '''
CONTENT TREE ALLOCATION:
Treat the shallow root as the externally fixed ownership frame. Place ONE content container below that implicit root, containing all of this group's content. Choose that child's row/column kind from the source's actual inner flow. This makes the contents independent of the shallow root's outer direction. Put the source inset either on root padding or on this child's margin, never both. Give this content container the usable frame width; its children may use narrower measured tracks.
For a horizontal rule followed by footer columns, the content container is a column: first the rule, then a nested row holding the columns. The rule and the column row must NOT be sibling children of an implicit row root. The same principle applies to a full-width heading above cards or an article containing a partial-height aside. Preserve parent relationships when correcting widths; do not flatten separate rows into one long row.
Compute the top inset from the TOPMOST visible child, including a thin rule or an empty colored bar, rather than from the first text below it. Then compute each later gap from the previous child's bottom to the next child's top. Every source offset is accounted for once. Do not add a text's absolute source offset again after inserting a preceding rule or spacer.
TEXT LINE BOXES:
OCR boxes measure painted glyph ink, not CSS text-box height. A four-line paragraph at lineHeight20 requires at least80px of text-box height even if its ink bounds are only72px high. Prefer natural text height; use an explicit text height only when it reserves enough room for every line. Use source-supported newline characters within one semantic text node to preserve a paragraph's observed wrapping, and give each line enough usable width. Do not represent a paragraph as separately positioned OCR lines. Determine the gap after the paragraph from its full line boxes, not its ink height. Fixed source card/background heights remain fixed; place text inside those surfaces with adequate padding.
For an otherwise blank rounded button, the required separator child can be transparent. Do not cover the parent's rounded corners with a full-size opaque rectangular child unless that inner rectangle is visible in the source.
'''


def build(model,case,group,arm,repair=None,preview=None):
    body,bindings,shallow=previous_build(model,case,group,arm,repair,preview)
    if arm=='dsl':
        first=body['input'][0]['content'][0]
        head,shared=first['text'].split('SHARED_SOURCE_EVIDENCE=',1)
        first['text']=head+CONTENT_FLOW+'\nSHARED_SOURCE_EVIDENCE='+shared
    return body,bindings,shallow
