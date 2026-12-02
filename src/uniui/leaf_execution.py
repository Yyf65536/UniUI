"""Opt-in execution of a shallow UniUI DSL, not a replacement perception model.

Positions and literal text are compiled; the model supplies non-text leaf art.
No source-image pixels, corrected OCR, score selection, clipping or font fitting
are introduced here. Bad/missing perception remains visible in the output.
"""
from __future__ import annotations

import json
from pathlib import Path

from .canvas import Canvas
from .dsl_execution import _inspect_source, _number, validate_region_dsl

_PROMPT = Path(__file__).resolve().parents[2] / 'prompts/codegen/leaf_execution.md'
_DECORATION = ('backgroundColor', 'borderColor', 'borderWidth', 'borderRadius',
               'borderTopWidth', 'borderBottomWidth', 'borderLeftWidth', 'borderRightWidth')


def build_leaf_plan(dsl: dict, canvas: Canvas, *, style_contract: str = 'legacy_v1',
                    paint_contract: str | None = None) -> dict:
    plan = _build_leaf_plan(dsl,canvas,style_contract=style_contract)
    from .leaf_paint_layers import apply_declared_layers
    return apply_declared_layers(plan, paint_contract)


def diagnose_leaf_schema(dsl: dict, canvas: Canvas, *, style_contract: str,
                         paint_contract: str | None = None) -> list:
    """Schema-only error list; never return a renderable out-of-bounds plan.

    All original schema/delegation/inner-box checks run. Only leaf-to-parent
    containment is deferred to the already-failing local bounds validator.
    Public build_leaf_plan and code generation retain strict containment.
    """
    try:
        plan = _build_leaf_plan(dsl,canvas,style_contract=style_contract,diagnostic_containment=True)
        from .leaf_paint_layers import apply_declared_layers
        apply_declared_layers(plan, paint_contract)
        return []
    except (ValueError,TypeError,KeyError) as exc:
        return ['LOCAL_EXECUTABLE_SCHEMA:'+str(exc)]


def _build_leaf_plan(dsl: dict, canvas: Canvas, *, style_contract: str,
                     diagnostic_containment: bool = False) -> dict:
    if style_contract not in ('legacy_v1', 'deterministic_opacity_v2', 'deterministic_edges_v3', 'dsl_revision_v4'):
        raise ValueError('UNKNOWN_LEAF_STYLE_CONTRACT')
    groups = validate_region_dsl(dsl, canvas, allow_background_gradients=style_contract == 'dsl_revision_v4')
    nodes = {node['id']: node for node in dsl['children']}
    leaves, warnings, seen = [], [], {dsl['id'], *nodes}
    for group in groups:
        for node in nodes[group['id']]['children']:
            if not isinstance(node, dict) or node.get('children'):
                raise ValueError('LEAF_EXECUTION_REQUIRES_SHALLOW_DSL')
            source_id = node.get('id')
            if not isinstance(source_id, str) or not source_id or source_id in seen:
                raise ValueError('LEAF_EXECUTION_ID')
            seen.add(source_id)
            style, props = node.get('style', {}), node.get('properties', {})
            if not isinstance(style, dict) or not isinstance(props, dict):
                raise ValueError('LEAF_EXECUTION_SCHEMA:' + source_id)
            offset, width, height = style.get('offset'), style.get('width'), style.get('height')
            if not (isinstance(offset, list) and len(offset) == 2 and
                    all(_number(v) for v in [*offset, width, height]) and width > 0 and height > 0):
                raise ValueError('LEAF_EXECUTION_GEOMETRY:' + source_id)
            x, y = offset
            # Match the existing local DSL validator's rounding tolerance; never clamp.
            if not diagnostic_containment and (x < -2 or y < -2 or x + width > group['width'] + 2 or y + height > group['height'] + 2):
                raise ValueError('LEAF_EXECUTION_OUT_OF_BOUNDS:' + source_id)
            if x < 0 or y < 0 or x + width > group['width'] or y + height > group['height']:
                warnings.append({'source_id': source_id, 'issue': 'rounding_overflow_preserved'})
            text = props.get('text')
            if node.get('type') == 'text' and not isinstance(text, str):
                raise ValueError('LEAF_EXECUTION_TEXT_MISSING:' + source_id)
            mode = 'text' if isinstance(text, str) else (
                'view' if node.get('type') == 'container' else 'model')
            if 'textDelegate' in props:
                target=next((n for n in nodes[group['id']]['children'] if n.get('id')==props['textDelegate']),None)
                if (node.get('type')!='button' or not isinstance(text,str) or target is None or target is node
                    or target.get('type')!='text' or target.get('properties',{}).get('text')!=text
                    or 'textDelegate' in target.get('properties',{})):
                    raise ValueError('INVALID_TEXT_DELEGATION:'+source_id)
                tx,ty=target['style']['offset'];tw,th=target['style']['width'],target['style']['height']
                if tx<x-2 or ty<y-2 or tx+tw>x+width+2 or ty+th>y+height+2:
                    raise ValueError('TEXT_DELEGATE_OUTSIDE_BUTTON:'+source_id)
                mode='view'
            if 'chartGeometry' in props:
                from .chart_geometry import validate_chart
                if mode != 'model':
                    raise ValueError('CHART_REQUIRES_ART_LEAF:' + source_id)
                validate_chart(props['chartGeometry'])
                mode = 'chart'
            if 'textBox' in props and mode != 'text':
                raise ValueError('TEXT_BOX_REQUIRES_TEXT:' + source_id)
            if 'textRuns' in props and mode != 'text':
                raise ValueError('INLINE_RUNS_REQUIRE_TEXT:' + source_id)
            leaf = {'key': f'l{len(leaves)+1:04d}', 'source_id': source_id,
                    'group_id': group['id'], 'type': node.get('type'), 'render_mode': mode,
                    'local_box': [x, y, width, height],
                    'global_box': [group['x'] + x, group['y'] + y, width, height],
                    # Like text color/size, explicit style wins over properties.
                    # Do not silently drop declared badge fills stored in properties.
                    'decoration': {k: style[k] if k in style else props[k]
                                   for k in _DECORATION if k in style or k in props},
                    'node': node}
            if style_contract in ('deterministic_edges_v3', 'dsl_revision_v4'):
                for key in ('borderTopColor', 'borderBottomColor', 'borderLeftColor', 'borderRightColor'):
                    if key in style or key in props:
                        value = style[key] if key in style else props[key]
                        if not isinstance(value, str) or not value.strip():
                            raise ValueError('LEAF_EDGE_COLOR:' + source_id + ':' + key)
                        leaf['decoration'][key] = value
            if 'chartBox' in props:
                box = props['chartBox']
                if mode != 'chart':
                    raise ValueError('CHART_BOX_REQUIRES_CHART:' + source_id)
                if (not isinstance(box, list) or len(box) != 4 or not all(_number(v) for v in box)
                    or min(box[2:]) <= 0 or x+box[0] < -2 or y+box[1] < -2
                    or x+box[0]+box[2] > group['width']+2
                    or y+box[1]+box[3] > group['height']+2):
                    raise ValueError('LEAF_CHART_BOX_GEOMETRY:' + source_id)
                # A transparent chart viewport may extend within its parent,
                # but its decorated surface does not move/expand with it.
                leaf['chart_box'] = list(box)
            if 'chartUnderlay' in props:
                from .chart_geometry import validate_grid_underlay
                if mode != 'chart':
                    raise ValueError('CHART_UNDERLAY_REQUIRES_CHART:' + source_id)
                validate_grid_underlay(props['chartUnderlay'])
                # Grid keeps the original surface coordinates even when the
                # independently measured data viewport extends within its group.
                leaf['chart_underlay'] = props['chartUnderlay']
            if style_contract in ('deterministic_opacity_v2', 'deterministic_edges_v3', 'dsl_revision_v4') and ('opacity' in style or 'opacity' in props):
                opacity = style['opacity'] if 'opacity' in style else props['opacity']
                if not _number(opacity) or not 0 <= opacity <= 1:
                    raise ValueError('LEAF_EXECUTION_OPACITY:' + source_id)
                if mode == 'model':
                    # Existing art may already implement this value (page60).
                    # Do not double-multiply it, strip arbitrary SVG styles, or
                    # pretend an internal-art audit has been performed.
                    warnings.append({'source_id': source_id,
                                     'issue': 'model_opacity_ownership_requires_art_review',
                                     'declared': opacity})
                else:
                    leaf['decoration']['opacity'] = opacity
            if mode == 'text':
                size = style.get('fontSize', props.get('fontSize'))
                if not _number(size) or size <= 0:
                    size = 12
                    warnings.append({'source_id': source_id, 'issue': 'missing_font_size_default_12'})
                line_height = style.get('lineHeight', size * 1.2)
                if not _number(line_height) or line_height <= 0:
                    raise ValueError('LEAF_EXECUTION_LINE_HEIGHT:' + source_id)
                align = style.get('textAlign', props.get('textAlign', 'left'))
                # Current Expo canvas is LTR; preserve logical alignment semantics.
                align = {'start': 'left', 'end': 'right'}.get(align, align)
                if align not in ('left', 'right', 'center', 'justify'):
                    raise ValueError('LEAF_EXECUTION_TEXT_ALIGN:' + source_id)
                weight = str(style.get('fontWeight', props.get('fontWeight', 'normal')))
                if weight not in ('normal', 'bold', *[str(x) for x in range(100, 1000, 100)]):
                    raise ValueError('LEAF_EXECUTION_FONT_WEIGHT:' + source_id)
                flow = props.get('textFlow')
                if flow not in (None, 'single_line', 'wrap'):
                    raise ValueError('LEAF_EXECUTION_TEXT_FLOW:' + source_id)
                leaf.update(text=text, text_style={
                    'fontSize': size, 'lineHeight': line_height, 'fontWeight': weight,
                    'color': style.get('color', props.get('color', '#111111')),
                    'textAlign': align, 'includeFontPadding': False},
                    single_line=('\n' not in text and (flow == 'single_line' or
                                 (flow is None and height < size * 1.8))),
                    explicit_lines=('\n' in text))
                if 'textRuns' in props:
                    from .inline_text_runs import validate_text_runs
                    validate_text_runs(text,props['textRuns'])
                    if not leaf['single_line'] or leaf['explicit_lines']:
                        raise ValueError('INLINE_RUNS_REQUIRE_SINGLE_LINE:' + source_id)
                    leaf['text_runs'] = props['textRuns']
                if 'textBox' in props:
                    box = props['textBox']
                    if (not isinstance(box, list) or len(box) != 4 or
                            not all(_number(v) for v in box) or min(box[2:]) <= 0 or
                            min(box[:2]) < -2 or box[0]+box[2] > width+2 or
                            box[1]+box[3] > height+2):
                        raise ValueError('LEAF_TEXT_BOX_GEOMETRY:' + source_id)
                    # Explicit independent text layout, relative to the decorated
                    # surface. No automatic clipping, shrinking, or image lookup.
                    leaf['text_box'] = list(box)
            leaves.append(leaf)
    return {'schema': 'leaf-execution-v1', 'canvas': list(canvas.size), 'groups': groups,
            'leaves': leaves, 'warnings': warnings,
            'text_policy': 'DSL literals and explicit line breaks, no ellipsis/shrink/clipping; intrinsic line widths may overflow; report that risk.',
            'scope': 'Only explicit DSL leaves are owned. Model leaf interiors and perception correctness are not guaranteed.'}


def leaf_codegen_prompt(dsl: dict, canvas: Canvas, *, style_contract: str = 'legacy_v1',
                        paint_contract: str | None = None) -> str:
    plan = build_leaf_plan(dsl, canvas, style_contract=style_contract, paint_contract=paint_contract)
    model_leaves = [leaf for leaf in plan['leaves'] if leaf['render_mode'] == 'model']
    return (_PROMPT.read_text(encoding='utf-8')
            .replace('{{KEYS}}', json.dumps([leaf['key'] for leaf in model_leaves]))
            .replace('{{LEAVES}}', json.dumps(model_leaves, ensure_ascii=False, indent=2))
            .replace('{{DSL}}', json.dumps(dsl, ensure_ascii=False)))


def compile_leaf_module(dsl: dict, canvas: Canvas, source: str,
                        allow_bound_arrows: bool = False,
                        allow_static_aliases: bool = False, *,
                        style_contract: str = 'legacy_v1',
                        paint_contract: str | None = None) -> str:
    plan = build_leaf_plan(dsl, canvas, style_contract=style_contract, paint_contract=paint_contract)
    expected = [leaf['key'] for leaf in plan['leaves'] if leaf['render_mode'] == 'model']
    actual = _inspect_source(source, allow_bound_arrows, allow_static_aliases)
    if len(actual) != len(set(actual)) or set(actual) != set(expected):
        raise ValueError('LEAF_SOURCE_ID_MISMATCH:' + json.dumps({'expected': expected, 'actual': actual}))
    dump = lambda value: json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    from .gradient_background import parse_linear_gradient
    uses_gradient = False

    def view(content, style, attributes, width, height):
        nonlocal uses_gradient
        gradient = parse_linear_gradient(style.get('backgroundColor'), width, height)
        tag = '__UniUIRN.View'
        if gradient is not None:
            uses_gradient = True
            tag = '__UniUILinearGradient'
            style = {k: v for k, v in style.items() if k != 'backgroundColor'}
            attributes += ''.join(' ' + k + '={' + dump(v) + '}' for k, v in gradient.items())
        return '<' + tag + attributes + ' style={' + dump(style) + '}>' + content + '</' + tag + '>'

    wrappers = []
    for z, group in enumerate(plan['groups']):
        group_style = {'position': 'absolute', 'left': group['x'], 'top': group['y'],
                       'width': group['width'], 'height': group['height'], 'zIndex': z}
        if group['background']:
            group_style['backgroundColor'] = group['background']
        children = []
        for leaf in (item for item in plan['leaves'] if item['group_id'] == group['id']):
            x, y, width, height = leaf['local_box']
            style = {**leaf['decoration'], 'position': 'absolute', 'left': x, 'top': y,
                     'width': width, 'height': height}
            if 'paint_z' in leaf:
                style['zIndex'] = leaf['paint_z']
            content = ''
            if leaf['render_mode'] == 'model':
                content = '{__UniUIReact.createElement(regions[' + dump(leaf['key']) + '])}'
            elif leaf['render_mode'] == 'chart':
                from .chart_geometry import chart_jsx
                box = leaf.get('chart_box')
                content = chart_jsx(leaf['node']['properties']['chartGeometry'],
                                    width if box is None else box[2], height if box is None else box[3])
                if box is not None:
                    content = view(content, {'position':'absolute','left':box[0],'top':box[1],
                                           'width':box[2],'height':box[3]}, '', box[2], box[3])
                if 'chart_underlay' in leaf:
                    underlay = chart_jsx(leaf['chart_underlay'], width, height)
                    underlay = view(underlay, {'position':'absolute','left':0,'top':0,
                                               'width':width,'height':height}, '', width, height)
                    content = underlay + content
            elif leaf['render_mode'] == 'text':
                text_style = dict(leaf['text_style'])
                box = leaf.get('text_box')
                text_container = style if box is None else {
                    'position': 'absolute', 'left': box[0], 'top': box[1],
                    'width': box[2], 'height': box[3]}
                if leaf['single_line'] or leaf['explicit_lines']:
                    # Intrinsic text width, not an ink-box width forced into ellipsis.
                    text_container.update(flexDirection='row', justifyContent={
                        'left': 'flex-start', 'right': 'flex-end', 'center': 'center', 'justify': 'flex-start'
                    }[text_style['textAlign']])
                    text_style['flexShrink'] = 0
                else:
                    text_style['width'] = width if box is None else box[2]
                literal = '{' + dump(leaf['text']) + '}'
                if 'text_runs' in leaf:
                    literal = ''.join('<__UniUIRN.Text key={' + dump('run'+str(i))
                        + '} allowFontScaling={false} style={' + dump({'color':run['color']}) + '}>'
                        + '{' + dump(run['text']) + '}</__UniUIRN.Text>' for i,run in enumerate(leaf['text_runs']))
                content = ('<__UniUIRN.Text allowFontScaling={false} style={' + dump(text_style) + '}>'
                           + literal + '</__UniUIRN.Text>')
                if box is not None:
                    content = view(content, text_container, '', box[2], box[3])
            children.append(view(content, style, ' key={' + dump(leaf['key']) + '} testID={'
                            + dump('uniui-region-' + leaf['key']) + '}', width, height))
        wrappers.append(view('\n'.join(children), group_style, ' key={' + dump(group['id']) + '} testID={'
                        + dump('uniui-region-' + group['id']) + '}', group['width'], group['height']))
    root_style = {'position': 'relative', 'width': canvas.width, 'height': canvas.height,
                  'backgroundColor': dsl['style']['backgroundColor']}
    body = view('\n'.join(wrappers), root_style, ' testID="uniui-canvas"', canvas.width, canvas.height)
    gradient_import = ("import { LinearGradient as __UniUILinearGradient } from 'expo-linear-gradient';\n"
                       if uses_gradient else '')
    chart_import = ("import { Svg as __UniUIChartSvg, Polyline as __UniUIChartPolyline, Rect as __UniUIChartRect } from 'react-native-svg';\n"
                    if any(l['render_mode']=='chart' for l in plan['leaves']) else '')
    return ("import * as __UniUIReact from 'react';\nimport * as __UniUIRN from 'react-native';\n" + gradient_import + chart_import
            + source.rstrip() + '\n\nexport default function GeneratedComponent(): __UniUIReact.ReactElement {\n'
            + '  return ' + body + ';\n}\n')
