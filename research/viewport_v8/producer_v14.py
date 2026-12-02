"""Prospective source-width brackets for initial local typography only."""
import json
from copy import deepcopy
from .producer_v11 import request as previous
from .source_advance_evidence_v3 import validated_chunk,compact

PREFIX='SOURCE_INITIAL_WIDTH_BRACKETS='
GUIDE=('INITIAL typography and track allocation: the table gives measured system-font size/width pairs '
    'bracketing each source OCR line width, in canonical CSS pixels. The full fixed measurement grid is 6–32px; '
    'these pairs are hypotheses, NOT recovered source fonts or a required size range. '
    'Inspect the source crop to choose family, weight and initial size; do not default every body label to14px '
    'or every small caption to12px. Source screenshots rescaled to375px may need smaller initial text. '
    'OCR boxes may include icons or spacing: especially for short counts and decorated titles, do not enlarge '
    'text mechanically to fill the OCR box. Values outside the measured grid stay explicitly unbracketed. '
    'For the chosen initial typography, jointly allocate the text track, parent padding/gaps and neighboring '
    'component footprints. Preserve source-supported line structure and semantic grouping. If a full source '
    'line at that font is wider than its source card, changing only margins cannot fix it. Do not clip, delete '
    'content, shrink artwork, or loosen geometry/position limits. Later accepted-output repairs must preserve '
    'accepted fonts; these hypotheses are only for deciding INITIAL typography.\n')


def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None,*,source_advances=None):
    evidence=None
    if stage=='local' and repair is None:
        assert source_advances is not None,'INITIAL_SOURCE_WIDTH_BRACKETS_REQUIRED'
        evidence=validated_chunk(entry,chunk,source_advances)
    body,bindings=previous(model,stage,entry,chunk,images,shallow,background,repair)
    if evidence is not None:
        body=deepcopy(body);content=body['input'][0]['content']
        plan=json.loads(content[0]['text'].split('SOURCE_AND_PLAN=',1)[1])
        content.append({'type':'input_text','text':GUIDE+PREFIX+json.dumps(compact(evidence,plan),ensure_ascii=False,separators=(',',':'),allow_nan=False)})
    return body,bindings
