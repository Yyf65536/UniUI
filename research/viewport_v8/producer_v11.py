"""Keep measured layout evidence in an explicitly requested bounded correction.

Previous producer reconstructs only previous_output/errors and drops extra
evidence. Initial generation and ordinary schema correction are unchanged.
"""
from copy import deepcopy
import json
from .producer_v10 import request as previous

PREFIX='One structural correction only.'
LAYOUT_PREFIX='ONE_SHARED_CORRECTION_WITH_MEASURED_LAYOUT='


def attach_layout_context(body,repair):
    if not repair or 'measured_layout_evidence' not in repair:return body
    assert 'previous_output' in repair and 'errors' in repair and 'constraints' in repair
    result=deepcopy(body)
    matches=[block for item in result['input'] for block in item['content']
             if block['type']=='input_text' and block['text'].startswith(PREFIX)]
    assert len(matches)==1,'CORRECTION_CONTEXT_BLOCK_MISSING_OR_DUPLICATED'
    matches[0]['text']=('This uses the existing single correction allowance; no third attempt. '
        'Fix the recorded layout failures while preserving content, accepted typography and source frames. '
        'The source/render line observations explain errors; they do not authorize clipping, font reduction or relaxed bounds.\n'
        +LAYOUT_PREFIX+json.dumps(repair,ensure_ascii=False,allow_nan=False))
    return result


def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None):
    body,bindings=previous(model,stage,entry,chunk,images,shallow,background,repair)
    if repair and 'measured_layout_evidence' in repair:
        assert stage=='local','LAYOUT_CORRECTION_REQUIRES_LOCAL_STAGE'
        body=attach_layout_context(body,repair)
    return body,bindings
