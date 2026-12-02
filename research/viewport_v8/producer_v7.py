"""Prospective source-aware schema; not used by frozen development12."""
from .producer_v6 import request as previous
from .source_schema import schema


def request(model, stage, entry, chunk, images, shallow=None, background=None, repair=None):
    body, bindings = previous(model, stage, entry, chunk, images, shallow, background, repair)
    if stage == 'local':
        body['text']['format']['schema'] = schema(chunk, entry)
        body['input'][0]['content'].insert(1, {'type': 'input_text', 'text':
            'The JSON schema now includes each root numeric width/height maximum from that exact source group, '
            'and removes backgroundColor from every node in source non_occluding groups. '
            'These are existing ownership/layer rules, not optional suggestions. Margins consume the same root extent. '
            'The host still validates all canonical rules and actual rendered glyphs; a schema-valid program can fail layout.'})
    return body, bindings
