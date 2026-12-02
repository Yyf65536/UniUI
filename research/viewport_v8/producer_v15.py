"""Prospective explicit action ownership; same source brackets and schema."""
from copy import deepcopy
from .producer_v14 import request as previous

GUIDE = ('ACTION OWNERSHIP: never put a button or checkbox under another button or checkbox. '
    'Use noninteractive row/column containers around cards that contain individual actions. '
    'Each action surface owns its label exclusively; do not add a whole-card action merely because a card contains a button. '
    'When distinct source-supported actions exist, preserve them as disjoint sibling action surfaces within the appropriate layout hierarchy. '
    'Preserve all source content, semantic grouping and required actions; do not delete an action from accepted output to make a check pass. '
    'A nested action surface is reported at its exact canonical node path before compilation.\n')


def request(model, stage, entry, chunk, images, shallow=None, background=None, repair=None, *, source_advances=None):
    body, bindings = previous(model, stage, entry, chunk, images, shallow, background, repair, source_advances=source_advances)
    if stage == 'local':
        body = deepcopy(body)
        body['input'][0]['content'].append({'type': 'input_text', 'text': GUIDE})
    return body, bindings
