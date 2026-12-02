"""Same initial prompt as producer14; source evidence also survives corrections.

No schema changes, output sanitization, model-specific prompts or score inputs.
The lock/restoration contains the legacy producer's global model side effect.
"""
import json
from copy import deepcopy
from viewport_v5 import run as legacy_config
from viewport_v8.producer_v14 import request as previous, GUIDE, PREFIX
from viewport_v8.direct_rn_v2 import request as previous_direct
from viewport_v8.source_advance_evidence_v3 import validated_chunk, compact
from .policy import model_policy, check_body, SCHEMA_INSTRUCTION, default_output_tokens

from paper_pipeline_v1.requests import _LOCK  # shared global producer across versions


def _isolated_call(fn, *args, **kwargs):
    with _LOCK:
        existed = hasattr(legacy_config, 'CURRENT_MODEL')
        before = getattr(legacy_config, 'CURRENT_MODEL', None)
        try:
            return fn(*args, **kwargs)
        finally:
            if existed:
                legacy_config.CURRENT_MODEL = before
            elif hasattr(legacy_config, 'CURRENT_MODEL'):
                del legacy_config.CURRENT_MODEL


def request(model, kind, entry, groups, images, shallow=None, background=None,
            repair=None, *, source_advances=None):
    model_policy(model)
    if kind not in ('shallow', 'local'):
        raise ValueError('UNKNOWN_DSL_STAGE')
    body, bindings = _isolated_call(previous, model, kind, entry, groups, images,
                                   shallow, background, repair, source_advances=source_advances)
    if kind == 'local' and repair is not None:
        evidence = validated_chunk(entry, groups, source_advances)
        blocks = body['input'][0]['content']
        plan = json.loads(blocks[0]['text'].split('SOURCE_AND_PLAN=', 1)[1])
        assert not any(PREFIX in b.get('text', '') for b in blocks)
        blocks.append({'type': 'input_text', 'text': GUIDE + PREFIX + json.dumps(
            compact(evidence, plan), ensure_ascii=False, separators=(',', ':'), allow_nan=False)})
    body['max_output_tokens'] = default_output_tokens(model)
    check_body(body)
    return body, bindings


def direct_request(model, entry, crop_dir, *, source_advances):
    model_policy(model)
    body, bindings = _isolated_call(previous_direct, model, entry, crop_dir)
    evidence = validated_chunk(entry, entry['preflight']['groups'], source_advances)
    blocks = body['input'][0]['content']
    plan = json.loads(blocks[0]['text'].split('SHARED_SOURCE_EVIDENCE=', 1)[1])
    table = compact(evidence, {'groups': plan['group_local_source_evidence']})
    table['source_lookup'] = 'same group SHARED_SOURCE_EVIDENCE.group_local_source_evidence.source_ocr'
    blocks.append({'type': 'input_text', 'text': GUIDE + PREFIX + json.dumps(
        table, ensure_ascii=False, separators=(',', ':'), allow_nan=False)})
    body['max_output_tokens'] = default_output_tokens(model)
    check_body(body)
    return body, bindings


def schema_text(body):
    check_body(body)
    return SCHEMA_INSTRUCTION + json.dumps(body['text']['format']['schema'], ensure_ascii=False)


def official_body(body):
    result = deepcopy(body)
    result['input'][0]['content'].append({'type': 'input_text', 'text': schema_text(body)})
    result['text']['format'] = {'type': 'json_object'}
    return result


def legacy_messages(body):
    """Semantic text/image sequence is identical to the official request."""
    canonical = official_body(body)
    return [{'role': m['role'], 'content': [
        {'text': b['text']} if b['type'] == 'input_text' else {'image': b['image_url']}
        for b in m['content']]} for m in canonical['input']]
