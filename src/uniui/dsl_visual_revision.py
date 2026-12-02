"""A bounded, score-blind visual revision of the executable DSL.

This is a reusable post-render stage, not a best-of selector. The caller owns
request accounting, deadlines and final rendering. A valid patch is not proof
of visual improvement; rejection/rollback and all negative scores must survive.
"""
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import re

from .art_reuse import reuse_art
from .dsl import extract_json_from_markdown
from .gradient_background import parse_linear_gradient
from .io_utils import encode_image, write_json, write_text
from .leaf_execution import build_leaf_plan, compile_leaf_module

CONTRACT = 'dsl_revision_v4'
MAX_UPDATES = 24
MAX_ADDITIONS = 8
STYLE_FIELDS = frozenset(('offset', 'width', 'height', 'backgroundColor', 'color',
    'fontSize', 'lineHeight', 'fontWeight', 'textAlign', 'borderRadius', 'borderWidth',
    'borderColor', 'borderTopWidth', 'borderBottomWidth', 'borderLeftWidth', 'borderRightWidth',
    'borderTopColor', 'borderBottomColor', 'borderLeftColor', 'borderRightColor'))
PROPERTIES_FIELDS = frozenset(('text', 'textRuns', 'textFlow', 'textBox', 'chartGeometry', 'chartBox'))
HEX = re.compile(r'#[0-9a-fA-F]{3,8}\Z')


def dsl_digest(dsl):
    return hashlib.sha256(json.dumps(dsl, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def _style(values):
    if not isinstance(values, dict) or set(values) - STYLE_FIELDS:
        raise ValueError('DSL_REVISION_STYLE_FIELDS')
    for key, value in values.items():
        if key == 'offset':
            if not isinstance(value, list) or len(value) != 2:
                raise ValueError('DSL_REVISION_OFFSET')
            numbers = value
        elif key in ('fontWeight', 'textAlign'):
            continue  # The executable leaf validator checks exact enums.
        elif key.endswith('Color') or key == 'color':
            if not isinstance(value, str):
                raise ValueError('DSL_REVISION_COLOR')
            if key == 'color' and (value == 'transparent' or
                    len(value) in (5,9) and HEX.fullmatch(value) and
                    int(value[-1:] if len(value)==5 else value[-2:],16)==0):
                raise ValueError('DSL_REVISION_INVISIBLE_TEXT_COLOR')
            if value != 'transparent' and not (HEX.fullmatch(value) and len(value) in (4,5,7,9)):
                if key != 'backgroundColor' or parse_linear_gradient(value, 100, 100) is None:
                    raise ValueError('DSL_REVISION_COLOR')
            continue
        else:
            numbers = [value]
        if any(not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x)
               for x in numbers):
            raise ValueError('DSL_REVISION_NONFINITE')
        if key != 'offset' and any(x < 0 for x in numbers):
            raise ValueError('DSL_REVISION_NEGATIVE_STYLE')
        if key in ('width','height','fontSize','lineHeight') and any(x <= 0 for x in numbers):
            raise ValueError('DSL_REVISION_POSITIVE_DIMENSION')


def apply_dsl_revision(dsl, response, canvas, *, response_contract=None):
    """Atomic typed updates; fixed canvas/group topology and preserved model art.

    No deletion, crop embedding, arbitrary code, hidden content, new model art,
    score input, guessed enum recovery, fuzzy matching or silent clamping.
    """
    before = build_leaf_plan(dsl, canvas, style_contract=CONTRACT)
    if not isinstance(response, dict) or set(response) != {'dsl_sha256', 'updates', 'add_text'}:
        raise ValueError('DSL_REVISION_SCHEMA')
    if response['dsl_sha256'] != dsl_digest(dsl):
        raise ValueError('DSL_REVISION_STALE')
    if response_contract not in (None, 'empty_sections_v1'):
        raise ValueError('DSL_REVISION_RESPONSE_CONTRACT')
    normalized=[]
    if response_contract=='empty_sections_v1' and isinstance(response['updates'],list):
        response=deepcopy(response)
        for index,patch in enumerate(response['updates']):
            if not isinstance(patch,dict):continue
            for field in ('style','properties'):
                if field not in patch:
                    patch[field]={}
                    normalized.append({'update_index':index,'field':field})
        # Only absent no-op sections are filled. Null, unknown keys, missing IDs,
        # reasons, stale hashes and semantic/geometry errors remain invalid.
    updates, additions = response['updates'], response['add_text']
    if (not isinstance(updates, list) or len(updates) > MAX_UPDATES or
            not isinstance(additions, list) or len(additions) > MAX_ADDITIONS):
        raise ValueError('DSL_REVISION_COUNT')
    value = deepcopy(dsl)
    groups = {g['id']: g for g in value['children']}
    nodes = {value['id']: value, **groups}
    nodes.update({n['id']: n for g in groups.values() for n in g['children']})
    modes = {n['source_id']: n['render_mode'] for n in before['leaves']}
    used = set()
    for patch in updates:
        if (not isinstance(patch, dict) or set(patch) != {'id', 'style', 'properties', 'reason'}
                or not isinstance(patch['id'], str) or patch['id'] not in nodes or patch['id'] in used
                or not isinstance(patch['reason'], str) or not patch['reason'].strip()):
            raise ValueError('DSL_REVISION_UPDATE')
        key = patch['id']; node = nodes[key]; used.add(key)
        _style(patch['style'])
        props = patch['properties']
        if not isinstance(props, dict) or set(props) - PROPERTIES_FIELDS:
            raise ValueError('DSL_REVISION_PROPERTIES')
        if key == value['id'] and (set(patch['style']) - {'backgroundColor'} or props):
            raise ValueError('DSL_REVISION_FIXED_CANVAS')
        if key in groups and (props or set(patch['style']) - {'offset','width','height','backgroundColor'}):
            raise ValueError('DSL_REVISION_GROUP_FIELDS')
        if modes.get(key) == 'model':
            if props or set(patch['style']) - {'offset'}:
                raise ValueError('DSL_REVISION_FIXED_ARTWORK')
        if 'text' in props and (not isinstance(props['text'], str) or not props['text'].strip()):
            raise ValueError('DSL_REVISION_TEXT')
        if 'text' in props and modes.get(key) != 'text':
            raise ValueError('DSL_REVISION_NO_MODE_CONVERSION')
        if {'chartGeometry','chartBox'} & set(props) and modes.get(key) != 'chart':
            raise ValueError('DSL_REVISION_EXISTING_CHART_ONLY')
        node.setdefault('style', {}).update(patch['style'])
        node.setdefault('properties', {}).update(props)
    for addition in additions:
        if (not isinstance(addition, dict) or set(addition) != {'group_id','id','text','style','reason'}
                or addition['group_id'] not in groups or not isinstance(addition['id'], str)
                or not re.fullmatch(r'vrev_[a-zA-Z0-9_-]{1,40}', addition['id'])
                or addition['id'] in nodes or not isinstance(addition['text'], str)
                or not addition['text'].strip() or not isinstance(addition['reason'], str)
                or not addition['reason'].strip()):
            raise ValueError('DSL_REVISION_ADDED_TEXT')
        _style(addition['style'])
        if not {'width','height','offset','fontSize'} <= set(addition['style']):
            raise ValueError('DSL_REVISION_ADDED_TEXT_GEOMETRY')
        node = {'id':addition['id'], 'type':'text', 'properties':{'text':addition['text']},
                'style':deepcopy(addition['style'])}
        groups[addition['group_id']]['children'].append(node)
        nodes[node['id']] = node
    after = build_leaf_plan(value, canvas, style_contract=CONTRACT)
    original_art = {n['source_id']: n for n in before['leaves'] if n['render_mode']=='model'}
    revised_art = {n['source_id']: n for n in after['leaves'] if n['render_mode']=='model'}
    if set(original_art) != set(revised_art) or any(original_art[k]['local_box'][2:] !=
                                                 revised_art[k]['local_box'][2:] for k in original_art):
        raise ValueError('DSL_REVISION_ART_INVARIANT')
    audit = {'schema':'dsl-visual-revision-v1', 'updates':len(updates), 'add_text':len(additions),
                   'before_sha256':dsl_digest(dsl), 'after_sha256':dsl_digest(value),
                   'source_grounding':'Model visual claims, not independently verified facts.',
                   'endpoint':'First schema-valid fixed-round edit; never selected using metrics.'}
    if response_contract:
        audit.update(response_contract=response_contract,normalized_empty_sections=normalized)
    return value,audit


def revision_messages(prompt, reference, rendered, native=None):
    content = [{'text':prompt}, {'text':'IMAGE 1 — ORIGINAL reference, the visual target.'},
               {'image':'data:image/png;base64,'+encode_image(reference)},
               {'text':'IMAGE 2 — CURRENT generated render. Correct toward IMAGE 1, not the reverse.'},
               {'image':'data:image/png;base64,'+encode_image(rendered)}]
    if native:
        content.extend([{'text':'IMAGE 3 — original at native detail, same page; coordinates still use the stated canonical canvas.'},
                        {'image':'data:image/png;base64,'+encode_image(native)}])
    return [{'role':'user','content':content}]


def revise_dsl_once(client, dsl, code, canvas, reference, rendered, directory, root,
                    *, evidence=None, native=None, render_diagnostics=None, response_contract=None):
    if response_contract not in (None,'empty_sections_v1'):
        raise ValueError('DSL_REVISION_RESPONSE_CONTRACT')
    directory.mkdir(parents=True, exist_ok=False)
    prompt = (root/'prompts/refinement/dsl_visual_revision.md').read_text()
    prompt += '\nCANVAS: '+json.dumps(list(canvas.size))
    prompt += '\nDSL_SHA256: '+dsl_digest(dsl)
    prompt += '\nCURRENT DSL:\n'+json.dumps(dsl, ensure_ascii=False, separators=(',', ':'))
    prompt += '\nFALLIBLE SHARED SOURCE EVIDENCE:\n'+json.dumps(evidence or {}, ensure_ascii=False, separators=(',', ':'))
    if render_diagnostics is not None:
        from .rendered_text_feedback import geometry_feedback,feedback_prompt
        context=geometry_feedback(render_diagnostics,build_leaf_plan(dsl,canvas,style_contract=CONTRACT))
        write_json(directory/'rendered-text-feedback.json',context)
        prompt+=feedback_prompt(context)
    if response_contract=='empty_sections_v1':
        prompt+='\nAn omitted style or properties section in an update is treated as an empty object (no changes). Explicit null and all other missing required fields remain invalid.\n'
    write_text(directory/'prompt.txt', prompt)
    response = client.complete(revision_messages(prompt, reference, rendered, native), json_format=True)
    write_text(directory/'response.txt', response)
    updated, audit = apply_dsl_revision(dsl, extract_json_from_markdown(response), canvas,
                                      response_contract=response_contract)
    before = build_leaf_plan(dsl, canvas, style_contract=CONTRACT)
    after = build_leaf_plan(updated, canvas, style_contract=CONTRACT)
    art, proof = reuse_art(code, before, after, root, allow_translation=True)
    compiled = compile_leaf_module(updated, canvas, art, allow_bound_arrows=True,
                                   allow_static_aliases=True, style_contract=CONTRACT)
    write_json(directory/'unified_dsl.json', updated)
    write_json(directory/'audit.json', {**audit, 'art_reuse':proof})
    write_text(directory/'revised.tsx', compiled)
    return directory/'revised.tsx', updated, audit
