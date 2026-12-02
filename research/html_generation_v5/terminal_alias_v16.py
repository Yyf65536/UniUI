"""Strict, source-bound removal of redundant terminal transport declarations."""
from copy import deepcopy
import json
from .method_v15 import decode


def normalize(payload, group, shallow):
    value = deepcopy(payload); changes = []
    root = next(g for g in shallow['groups'] if g['id'] == group['id'])
    def remove(style, key, expected, path, evidence):
        if key not in style:
            return
        actual = style[key]
        equal = actual == expected
        if isinstance(expected, (int, float)):
            equal = isinstance(actual, (int, float)) and not isinstance(actual, bool) and abs(actual-expected) < 1e-9
        if equal:
            del style[key]
            changes.append(dict(path=path+'/'+key, value=actual, authoritative_value=expected, evidence=evidence))
    style = value.get('style', {})
    if isinstance(style, dict):
        box = group['box']
        remove(style, 'width', box[2]-box[0], '/style', 'Host ownership frame width')
        remove(style, 'height', box[3]-box[1], '/style', 'Host ownership frame height')
        remove(style, 'flexDirection', root['layout'], '/style', 'Shared shallow root direction')
    def walk(node, path):
        if not isinstance(node, dict):
            return
        kind = node.get('kind'); style = node.get('style', {})
        direction = kind if kind in ('row', 'column') else node.get('layout') if kind == 'button' else None
        if direction in ('row', 'column') and isinstance(style, dict):
            remove(style, 'flexDirection', direction, path+'/style', 'Typed container direction already present')
        children = node.get('children', [])
        for i, child in enumerate(children if isinstance(children, list) else []):
            walk(child, path+'/children/'+str(i))
    children = value.get('children', [])
    for i, node in enumerate(children if isinstance(children, list) else []):
        walk(node, '/children/'+str(i))
    return value, changes


def recover(text, body, case, group, shallow):
    original, strict = decode(text, body, case, group, shallow, 'dsl')
    assert original is None, 'RECOVERY_ONLY_FOR_STRICTLY_FAILED_TERMINAL_OUTPUT'
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None, dict(recovered=False, reason='terminal_response_not_json', strict=strict)
    if not isinstance(payload, dict):
        return None, dict(recovered=False, reason='terminal_response_not_object', strict=strict)
    normalized, changes = normalize(payload, group, shallow)
    if not changes:
        return None, dict(recovered=False, reason='no_proven_redundant_declaration', strict=strict)
    canonical, validation = decode(json.dumps(normalized, ensure_ascii=False), body, case, group, shallow, 'dsl')
    return canonical, dict(recovered=canonical is not None, strict=strict, after=validation,
                           normalized_payload=normalized, redundant_declarations=changes,
                           semantic_styles_text_actions_rewritten=False,
                           policy='Only remove declarations exactly equal to existing host dimensions or typed container directions. Retain conflicting values and every other invalid field. Run the unchanged strict recursive/canonical validator and compiler afterward.')
