"""Early literal-owner diagnostics, with no inferred or copied source text."""
from copy import deepcopy
from .group_checkpoints import digest

CONTRACT = 'explicit_source_label_owner_v1'
POLICY = ('A delegated button retains its own explicit exact literal matching '
    'the existing text sibling. Reject incomplete declarations before inner-box '
    'conversion, using the same original repair budget. Never infer/copy text, '
    'delete repeated occurrences, change geometry or relax existing ownership gates.')


def validate_config(config):
    value = config.get('source_explicit_label_owner_contract')
    if value is None: return None
    if value != CONTRACT: raise ValueError('UNKNOWN_EXPLICIT_LABEL_OWNER_CONTRACT')
    if config.get('local_inner_text_box_contract') != 'source_typed_inner_text_box_v1':
        raise ValueError('EXPLICIT_LABEL_OWNER_REQUIRES_INNER_TEXT_BOX')
    return value


def prompt_suffix(contract):
    if contract != CONTRACT: raise ValueError('UNKNOWN_EXPLICIT_LABEL_OWNER_CONTRACT')
    return ('\nEXPLICIT LABEL OWNER '+CONTRACT+': If a button declares '
        'properties.textDelegate, the button MUST also declare properties.text '
        'as the SAME exact literal as its existing target text sibling. The '
        'button literal is ownership metadata; ONLY the sibling renders it. '
        'No textBox or textRuns on the delegated button. A genuinely text-free '
        'surface uses a container or ordinary text-free button with NO '
        'textDelegate, plus its independent text sibling. Do not invent a '
        'literal or delete a real repeated occurrence. These rules apply to '
        'FULL source skeletons and FULL canonical repairs; existing geometry '
        'PATCH permissions and all source/bounds/content rules remain.\n')


def assess(response, source_bindings, contract=None):
    if contract is None: return None
    if contract != CONTRACT: raise ValueError('UNKNOWN_EXPLICIT_LABEL_OWNER_CONTRACT')
    nodes = response['children']; ids = {}
    for node in nodes:
        if (not isinstance(node,dict) or not isinstance(node.get('id'),str)
                or not node['id'] or node['id'] in ids
                or not isinstance(node.get('properties',{}),dict)):
            raise ValueError('EXPLICIT_LABEL_OWNER_LEAF_SCHEMA')
        ids[node['id']] = node
    records = []
    for node in nodes:
        props = node.get('properties', {})
        if not isinstance(props, dict) or 'textDelegate' not in props: continue
        identity = str(node.get('id'))
        if node.get('type') != 'button' or not isinstance(props.get('text'), str):
            raise ValueError('EXPLICIT_LABEL_OWNER_BUTTON_LITERAL_REQUIRED:'+identity)
        target = ids.get(props['textDelegate']) if isinstance(props['textDelegate'], str) else None
        if (target is None or target.get('type') != 'text'
                or target.get('properties', {}).get('text') != props['text']):
            raise ValueError('EXPLICIT_LABEL_OWNER_MATCHING_TEXT_REQUIRED:'+identity)
        records.append({'button_id': node['id'], 'target_id': target['id'], 'literal': props['text']})
    return {'schema': CONTRACT, 'raw_sha256': digest(response),
        'source_bindings': deepcopy(source_bindings), 'delegations': records,
        'no_response_fields_changed': True, 'policy': POLICY}
