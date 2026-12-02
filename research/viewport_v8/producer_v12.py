"""Prospective initial line-capacity guidance; no changes to correction requests."""
import json
from copy import deepcopy
from .producer_v11 import request as previous
from .source_advance_evidence_v2 import validated_chunk

PREFIX='SOURCE_REFERENCE_TEXT_ADVANCES='
GUIDE=('Before choosing INITIAL typography, compare each source line and its crop with these browser text widths. '
    'Widths are at four fixed reference settings (system 12/14px, weight400/600), NOT recovered source font sizes. '
    'All values are canonical CSS pixels; do not reuse native screenshot pixel sizes. '
    'Choose initial typography, semantic row/column tracks and line spacing together so source-supported lines and '
    'neighboring components retain their positions. Account for parent padding, gaps, artwork footprints and siblings. '
    'Do not assume removing padding can solve every width mismatch; stretching text across a source card can still '
    'misplace it. OCR may contain recognition or box errors, and font family/weight are uncertain: inspect the crop. '
    'Do not copy a reference font mechanically, delete content, merge distinct source lines, clip, narrow artwork '
    'footprints, or relax geometry limits to pass. This evidence is only for initial generation; accepted typography '
    'remains immutable during later layout repair.\n')


def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None,*,source_advances=None):
    if stage=='local' and repair is None:
        assert source_advances is not None,'INITIAL_SOURCE_ADVANCES_REQUIRED'
        evidence=validated_chunk(entry,chunk,source_advances)
    body,bindings=previous(model,stage,entry,chunk,images,shallow,background,repair)
    if stage=='local' and repair is None:
        body=deepcopy(body)
        body['input'][0]['content'].append({'type':'input_text','text':GUIDE+PREFIX+json.dumps(evidence,ensure_ascii=False,allow_nan=False)})
    return body,bindings
