"""Additive shared inline-text contract; no layout or content repair.

A text leaf may contain typed runs. Its complete text remains authoritative for
source matching, and run texts must concatenate exactly, including whitespace.
Runs are inline typography, never additional flex/layout nodes.
"""
from copy import deepcopy
import sys
from viewport_v2 import dsl as legacy
from viewport_v3.contracts import schema_errors
from viewport_v4.contracts import check_local as base_check_local
from viewport_v4.compiler import compose as base_compose

BASE_VALIDATE_NODE = legacy.validate_node
RUN_STYLE_KEYS = {'fontFamily', 'fontWeight', 'fontStyle', 'fontSize',
                  'letterSpacing', 'color', 'textDecorationLine'}


def run_schema():
    properties = {k: dict(enum=sorted(legacy.ENUMS[k]))
                  for k in RUN_STYLE_KEYS if k in legacy.ENUMS}
    properties.update(color=dict(type='string', pattern='^#[0-9a-fA-F]{6}$'),
                      fontSize=dict(type='number', exclusiveMinimum=0),
                      letterSpacing=dict(type='number', minimum=0))
    return dict(type='array', minItems=1, maxItems=80, items=dict(
        type='object', additionalProperties=False, required=['text', 'style'],
        properties=dict(text=dict(type='string', minLength=1), style=dict(
            type='object', additionalProperties=False, properties=properties))))


def inspect_runs(value):
    """Reject unknown run fields and any text loss before projecting validation."""
    errors = []
    def visit(obj, path=''):
        if isinstance(obj, list):
            for i, v in enumerate(obj): visit(v, path+'/'+str(i))
        elif isinstance(obj, dict):
            if 'runs' in obj:
                if obj.get('kind') != 'text':
                    errors.append(dict(stage='inline_runs', code='RUNS_ON_NON_TEXT', path=path+'/runs'))
                sub = schema_errors(obj['runs'], run_schema(), 'inline_runs')
                for e in sub: e['path'] = path+'/runs'+e['path']
                errors.extend(sub)
                if not sub:
                    if ''.join(r['text'] for r in obj['runs']) != obj.get('text'):
                        errors.append(dict(stage='inline_runs', code='RUN_TEXT_CONSERVATION', path=path+'/runs',
                                           message='Run texts must concatenate exactly to text, including spaces/newlines.'))
                    lh = obj.get('style', {}).get('lineHeight')
                    for i, r in enumerate(obj['runs']):
                        size = r['style'].get('fontSize')
                        if type(size) in (int, float) and type(lh) in (int, float) and size > lh:
                            errors.append(dict(stage='inline_runs', code='RUN_FONT_EXCEEDS_LINE_HEIGHT',
                                               path=path+'/runs/'+str(i)+'/style/fontSize'))
            for k, v in obj.items():
                if k != 'runs': visit(v, path+'/'+str(k))
    visit(value)
    return errors


def plain(value):
    if isinstance(value, list): return [plain(v) for v in value]
    if isinstance(value, dict): return {k: plain(v) for k, v in value.items() if k != 'runs'}
    return value


def check_local(value, shallow, groups):
    result = base_check_local(plain(value), shallow, groups)
    result['issues'].extend(inspect_runs(value))
    result['valid'] = not result['issues']
    result['value'] = deepcopy(value)
    return result


def validate_node(node, ids=None, depth=0):
    errors = inspect_runs(node)
    if errors: raise ValueError(errors)
    return BASE_VALIDATE_NODE(plain(node), ids, depth)


def compose(shallow, local, pre):
    result = check_local(local, shallow, pre['groups'])
    if not result['valid']: raise ValueError(result['issues'])
    dsl = base_compose(shallow, plain(local), pre)
    roots = {g['group_id']: g['root'] for g in local['locals']}
    for component in dsl['components']:
        component['root'] = deepcopy(roots[component['id']])
    dsl['bindings']['local_sha256'] = legacy.digest(local)
    if any('runs' in n for n in nodes(local)):
        dsl['extensions'] = ['typed-inline-text-runs-v19']
    return dsl


def nodes(value):
    if isinstance(value, list):
        for v in value: yield from nodes(v)
    elif isinstance(value, dict):
        if 'kind' in value and 'id' in value: yield value
        for k, v in value.items():
            if k != 'runs': yield from nodes(v)


def enable():
    """Register only in an explicitly started V19 process; old files stay frozen."""
    from .compiler_html_v19 import compile_html
    from paper_pipeline_html_v1.compiler import compile_html as original_compile
    # Imported-by-value references in the unchanged composition/feedback stages
    # must point to the versioned compiler/validator as well.
    for name, module in list(sys.modules.items()):
        if not name.startswith(('paper_', 'viewport_', 'html_generation_v5')) or module is None:
            continue
        if name in {__name__, 'html_generation_v5.compiler_html_v19'}: continue
        if getattr(module, 'compile_html', None) is original_compile:
            module.compile_html = compile_html
        if getattr(module, 'check_local', None) is base_check_local:
            module.check_local = check_local

