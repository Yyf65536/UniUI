"""Development Flutter backend for the frozen v17 uniui-viewport-v4 DSL.

API: compile_flutter(dsl) -> (self-contained Dart library, provenance report).
The library exports GeneratedScreen, buildDsl, validateDsl and measureDsl.
Use a MaterialApp ancestor and the source canvas in logical pixels. There is
no automatic safe-area inset, device scaling, screenshot repair or paid API.
"""
from __future__ import annotations

import base64
import json
import math
from pathlib import Path


def validate_dsl(dsl):
    """Apply the frozen node/style/topology contracts without normalizing input."""
    from viewport_v2.dsl import validate_node, validate_shallow
    from viewport_v4.topology import validate as validate_topology
    # Exact v17 typed-style gate, kept local so offline compilation does not
    # import request-stage HTTP clients / jsonschema through schema.py.
    text_style = {'color', 'fontSize', 'lineHeight', 'fontWeight', 'fontFamily',
                  'textAlign', 'textDecorationLine'}

    if not isinstance(dsl, dict) or dsl.get('schema') != 'uniui-viewport-v4':
        raise ValueError('UNIFIED_SCHEMA')
    canvas = dsl.get('canvas')
    if (not isinstance(canvas, list) or len(canvas) != 2 or
            any(type(x) not in (int, float) or not math.isfinite(x) or x <= 0 for x in canvas)):
        raise ValueError('CANVAS')
    components = dsl.get('components')
    if not isinstance(components, list) or not components:
        raise ValueError('COMPONENTS')
    plan = {'schema': 'uniui-shallow-v2', 'background': dsl['background'], 'groups': [
        {'id': c['id'], 'component': c['component'], 'role': c['role'], 'layout': c['root']['kind']}
        for c in components]}
    validate_shallow(plan, components)
    # Frozen topology validation uses assertions: do not let python -O bypass it.
    if not __debug__:
        raise RuntimeError('Topology validation requires Python without -O')
    validate_topology(dsl['topology'], components, canvas)
    ids = set()
    reserved = {'uniform-viewport', *(c['id'] for c in components)}
    traces = []

    def walk(node, ancestors):
        if node['kind'] not in ('text', 'input', 'icon'):
            forbidden = text_style - ({'color'} if node['kind'] == 'checkbox' else set())
            bad = forbidden.intersection(node.get('style', {}))
            if bad:
                raise ValueError('STYLE_COMPONENT_TYPE:' + node['id'] + ':' + ','.join(sorted(bad)))
        if node['id'] in reserved:
            raise ValueError('TRACE_ID_COLLISION:' + node['id'])
        traces.append({'id': node['id'], 'kind': node['kind'], 'ancestors': ancestors,
                       'action': node.get('action')})
        for child in node.get('children', []):
            walk(child, [*ancestors, node['id']])

    for component in components:
        validate_node(component['root'], ids)
        walk(component['root'], [component['id']])
    return traces


def compile_flutter(dsl):
    """Embed exact JSON in a standalone Flutter library; never change its styles."""
    from viewport_v2.dsl import digest

    traces = validate_dsl(dsl)
    runtime = Path(__file__).with_name('dsl_runtime.dart').read_text(encoding='utf-8')
    payload = base64.b64encode(json.dumps(dsl, ensure_ascii=False, allow_nan=False,
                                         separators=(',', ':')).encode()).decode('ascii')
    code = runtime + '\n\n' + '''// Exact source DSL, encoded only to avoid Dart string interpolation.
final Map<String, dynamic> generatedDsl = Map<String, dynamic>.from(
  jsonDecode(utf8.decode(base64Decode('__PAYLOAD__'))) as Map);

class GeneratedScreen extends StatelessWidget {
  const GeneratedScreen({super.key, this.onAction, this.onInput, this.traceKeys});
  final DslAction? onAction;
  final DslInput? onInput;
  final Map<String, GlobalKey>? traceKeys;
  @override
  Widget build(BuildContext context) => buildDsl(generatedDsl,
    onAction: onAction, onInput: onInput, traceKeys: traceKeys);
}
'''.replace('__PAYLOAD__', payload)
    report = {
        'dsl_sha256': digest(dsl), 'node_count': len(traces), 'node_trace': traces,
        'named_components': [c['component'] for c in dsl['components']],
        'trace_ids': ['uniform-viewport', *[c['id'] for c in dsl['components']],
                      *[n['id'] for n in traces]],
        'backend': 'Flutter; frozen v17 unified DSL; development adapter',
        'evaluation_status': 'development reuse, not independent evaluation',
        'canvas': dsl['canvas'], 'source_dsl_preserved': True,
        'layout': 'Recursive flex boxes; source flow topology; reviewed group overlay layers; no leaf coordinates or content clipping',
        'business_logic': 'Inputs emit id/value; buttons and checkboxes emit action (or node id). Checkbox state is source-controlled.',
        'limitations': [
            'Flutter font fallback, glyph metrics and editable-field intrinsic width are backend-dependent.',
            'No claim of pixel identity with RN-Web/Yoga, native-device equivalence or general responsiveness.',
            'Source canvas uses logical pixels; viewport insets and physical-pixel scaling belong to the harness.',
            'No inferred navigation or backend business logic; checkbox transitions require new app state.',
        ],
    }
    return code, report


if __name__ == '__main__':
    import argparse
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dsl', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    source, proof = compile_flutter(json.loads(args.dsl.read_text(encoding='utf-8')))
    args.output.write_text(source, encoding='utf-8')
    if args.report:
        args.report.write_text(json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
