"""Model-neutral flat transport; canonical DSL and geometry gates unchanged."""
from viewport_v6.producer import request as previous_request
from viewport_v5 import run as previous_config
from .flat_wire import schema

def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None):
    previous_config.CURRENT_MODEL=model
    body,bindings=previous_request(stage,entry,chunk,images,shallow,background,repair)
    body['model']=model
    if stage=='local':body['text']['format']['schema']=schema(chunk)
    for message in body['input']:
        for content in message['content']:
            if content['type']!='input_text':continue
            text=content['text'].replace('GLM CONTRACT REMINDER:','CONTRACT REMINDER:')
            text=text.replace('LOCAL: only provide style and children of each requested group root.',
                'LOCAL: provide style and a flat nodes array for each requested group. Every node has a parent ID: root for direct group children, otherwise the ID of its parent container. Never emit children arrays. The order of nodes sharing a parent defines sibling order. The host reconstructs the actual hierarchical DSL without guessing or changing content.')
            text=text.replace('A button owns nonempty children and explicit row/column layout.',
                'Every button has explicit row/column layout and at least one node whose parent is that button ID; every row/column also has at least one child by parent reference.')
            # Remove a former page-specific reminder: the contract applies to
            # every screenshot and no page-specific layout is prescribed.
            text=text.replace('Preserve the share button as a real button at top-right on the article page.',
                'Preserve every source action as a functional button at its source position, even if its icon is replaced by a neutral glyph.')
            content['text']=text
    body['input'][0]['content'].append({'type':'input_text','text':
        'SOURCE SPATIAL REASONING: before emitting, identify which branches are beside each other and which are above/below. A headline above an item is a column containing headline and item rows, not a single long row. Source badges beside an icon must not become an extra vertical row that increases item height. Distinguish the group ownership envelope from the smaller visible content region; neither implies generic centered or space-between alignment. Keep the source component centers and source typography. Ownership is a limit, not a requirement to fill every pixel. Root fixed width/height must not exceed available dimensions. Do not alter, delete, truncate or shrink content to force a fit.'})
    return body,bindings
