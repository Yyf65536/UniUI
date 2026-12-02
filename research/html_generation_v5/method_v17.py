"""Generate with an additive, explicit font registry on the existing flat DSL."""
from viewport_v2 import dsl
from .method_v11 import build as previous_build, decode
from .method_v11 import enable_typography as previous_enable


FAMILIES = ('Arial', 'Georgia', 'Verdana')


def enable_typography():
    previous_enable()
    dsl.ENUMS['fontFamily'].update(FAMILIES)


def build(model, case, group, arm, repair=None, preview=None):
    enable_typography()
    body, bindings, shallow = previous_build(model, case, group, arm, repair, preview)
    first = body['input'][0]['content'][0]
    head, evidence = first['text'].split('SHARED_SOURCE_EVIDENCE=', 1)
    head = head.replace('fontFamily is system, sans-serif, serif or monospace.',
                        'fontFamily is system, sans-serif, serif, monospace, Arial, Georgia or Verdana. Use the exact token spelling.')
    head += '\nFONT REGISTRY: the shared measured candidates also include Arial, Georgia and Verdana at the same weights and16px reference size. These are additional choices, not source font labels. Select the family and weight by glyph shape, actual ink height and measured text advance together. Preserve source line wrapping and column geometry; do not assume a named font is always better than a generic family. No font is automatically substituted after generation.\n'
    first['text'] = head+'SHARED_SOURCE_EVIDENCE='+evidence
    return body, bindings, shallow
