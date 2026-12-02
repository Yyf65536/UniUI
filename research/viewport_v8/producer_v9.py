"""Prospective host-owned group root; not used in development12 or14."""
from copy import deepcopy
import json
from .producer_v8 import request as previous
from .producer_v5 import EDGE_EXAMPLE
from .owned_root_wire import schema


def request(model, stage, entry, chunk, images, shallow=None, background=None, repair=None):
    body, bindings = previous(model, stage, entry, chunk, images, shallow, background, repair)
    if stage != 'local':
        return body, bindings
    body['text']['format']['schema'] = schema(chunk, entry)
    example = deepcopy(EDGE_EXAMPLE)
    example['groups']['g99']['style'].pop('height')
    for block in body['input'][0]['content']:
        if block['type'] != 'input_text':
            continue
        text = block['text'].replace(json.dumps(EDGE_EXAMPLE, ensure_ascii=False), json.dumps(example, ensure_ascii=False))
        text = text.replace('Its root may use extent_width and extent_height, never the canvas bottom/right coordinate.',
            'The host binds the root to extent_width and extent_height; never emit root dimensions or margins yourself.')
        text = text.replace('each root numeric width/height maximum from that exact source group',
            'a host-owned exact source frame for every root')
        block['text'] = text
    body['input'][0]['content'].insert(1, {'type': 'input_text', 'text':
        'SOURCE-OWNED ROOT CONTRACT: the host already positions each group and now binds its root to the exact local '
        'source width/height with zero outside margins. Root style MUST NOT contain width, height, minWidth, maxWidth, '
        'minHeight, marginLeft, marginRight, marginTop, marginBottom, flex or alignSelf. This is explicit in the schema. '
        'Use root padding/gap/alignment or nested rows/columns for interior source placement. '
        'All child nodes retain the normal style vocabulary and must fit the same source ownership. '
        'Do not encode canvas offsets again, move the outer group, shrink fonts, clip, remove content or change source frames. '
        'The host adds framing during lossless lowering; it never removes invalid fields from your response.'})
    return body, bindings
