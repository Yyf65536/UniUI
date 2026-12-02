"""Conservative, opt-in response wrapper recovery; never repair JSON content."""
import hashlib
import json
import re

from .local_object_contract import parse_unique_json

CONTRACT='source_json_boundary_v1'


def parse_source_object_response(response):
    if not isinstance(response,str):raise ValueError('SOURCE_RESPONSE_TEXT_REQUIRED')
    text=response.strip();opening=re.match(r'^```(?:json)?\s*',text)
    if opening:text=text[opening.end():]
    if not text.startswith('{'):raise ValueError('SOURCE_RESPONSE_OBJECT_AT_START_REQUIRED')
    # raw_decode only finds the boundary. Its result is NEVER accepted: the
    # exact slice is then parsed with duplicate-key/nonfinite-value rejection.
    _,end=json.JSONDecoder().raw_decode(text)
    payload=text[:end];tail=text[end:].strip();wrapper=[]
    if opening:
        if not tail.startswith('```'):raise ValueError('SOURCE_RESPONSE_UNCLOSED_FENCE')
        tail=tail[3:].strip();wrapper.append('single_json_fence')
    elif tail.startswith('```') or tail.startswith('``'):
        match=re.match(r'^`{2,3}(?!`)\s*',tail)
        if match:tail=tail[match.end():];wrapper.append('closing_markdown_marker')
    annotation=tail
    if tail:
        if tail=='[结束代码块]' and any(w in wrapper for w in ('single_json_fence','closing_markdown_marker')):
            # Only the exact observed label after ONE closing marker; not an
            # arbitrary bracketed footer or another JSON object/array.
            wrapper.append('literal_code_block_end_label')
        elif not re.match(r'^(?:\*\*)?(?:说明|Explanation)(?:\*\*)?\s*[:：]',tail):
            raise ValueError('SOURCE_RESPONSE_UNKNOWN_TRAILER')
        elif any(marker in tail for marker in ('{','[','```')):
            raise ValueError('SOURCE_RESPONSE_MULTIPLE_OR_AMBIGUOUS_OBJECT')
        else:wrapper.append('known_explanation_footer')
    value=parse_unique_json(payload)
    if not isinstance(value,dict):raise ValueError('SOURCE_RESPONSE_OBJECT_REQUIRED')
    return value,{'schema':CONTRACT,'source_response_sha256':hashlib.sha256(response.encode()).hexdigest(),
        'json_payload_sha256':hashlib.sha256(payload.encode()).hexdigest(),
        'wrappers':wrapper,'annotation_chars':len(annotation),
        'annotation_sha256':hashlib.sha256(annotation.encode()).hexdigest(),
        'policy':'One object at start, optional single JSON fence and known non-structured explanation footer, or exact observed code-block-end label after its closing marker only. JSON bytes unchanged; no syntax, coordinate or semantic correction. Original response retained.'}
