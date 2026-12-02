"""Read-only GROUP-coordinate evidence for one unambiguous literal owner.

These are source ink diagnostics, never selected widget coordinates or repairs.
The existing component attribution must succeed before added guidance is exposed.
"""
import json
import math

from .local_component_edits import component_repair_spec

CONTRACT = 'single_control_group_witness_v1'


def finite_box(value):
    return (isinstance(value, list) and len(value) == 4
        and all(type(v) in (int, float) and math.isfinite(v) for v in value)
        and min(value[2:]) > 0)


def witnesses(children, parent, errors):
    result = {'schema': CONTRACT, 'witnesses': [], 'abstentions': [],
        'policy': 'Existing source glyph ink converted to GROUP units only. '
            'Not a selected widget target, surface size, automatic position repair '
            'or proof the source OCR is correct. No new authority or observation.'}
    try:
        component_repair_spec(children, parent, errors)
        origin = parent['style']['offset']
        if (not isinstance(origin, list) or len(origin) != 2 or
                any(type(v) not in (int, float) or not math.isfinite(v) for v in origin)):
            raise ValueError('INVALID_GROUP_ORIGIN')
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        result['abstentions'].append({'reason': 'unattributed_or_invalid', 'error': str(exc)})
        return result
    nodes = {n['id']: n for n in children}
    for error in errors:
        if not error.startswith('SOURCE_CONTROL_GEOMETRY_CONFLICT:'):
            continue
        issue = json.loads(error.split(':', 1)[1]); identities = issue['node_ids']
        if len(identities) != 1:
            continue
        node = nodes[identities[0]]; literal = issue.get('literal')
        props = node.get('properties', {})
        boxes = [issue.get(k) for k in
            ('source_box_canvas_xywh', 'independent_source_box_canvas_xywh')]
        if (not isinstance(literal, str) or props.get('text') != literal or
                sum(n.get('properties', {}).get('text') == literal for n in children) != 1 or
                any(not finite_box(b) for b in boxes) or 'textDelegate' in props):
            result['abstentions'].append({'node_id': node['id'],
                'reason': 'ambiguous_literal_dependency_or_ink'})
            continue
        style = node['style']; x, y = style['offset']
        converted = [[b[0] - origin[0], b[1] - origin[1], *b[2:]] for b in boxes]
        if any(not finite_box(b) for b in converted):
            result['abstentions'].append({'node_id':node['id'],'reason':'nonfinite_group_conversion'})
            continue
        row = {'literal': literal, 'node_id': node['id'],
            'group_origin_canvas_xy': list(origin),
            'approximate_group_ink_xywh': converted[0],
            'independent_approximate_group_ink_xywh': converted[1],
            'confidence_unmodified': issue.get('source_ocr_confidence'),
            'raw_surface_group_xywh': [x, y, style['width'], style['height']],
            'limits': 'Ink is fallible observed text, NOT a button size or chosen '
                'position. A center discrepancy is diagnostic, not a coordinate move.'}
        if 'textBox' in props:
            box = props['textBox']
            if not finite_box(box):
                result['abstentions'].append({'node_id': node['id'],
                    'reason': 'invalid_existing_inner_box'})
                continue
            inner = [x + box[0], y + box[1], *box[2:]]
            if not finite_box(inner):
                result['abstentions'].append({'node_id':node['id'],'reason':'nonfinite_inner_conversion'})
                continue
            row['raw_declared_inner_group_xywh'] = inner
            row['ink_center_minus_declared_inner_center_xy'] = [
                converted[0][k] + converted[0][k+2]/2 - inner[k] - inner[k+2]/2
                for k in (0, 1)]
            if not all(math.isfinite(v) for v in row['ink_center_minus_declared_inner_center_xy']):
                result['abstentions'].append({'node_id':node['id'],'reason':'nonfinite_center_diagnostic'})
                continue
        result['witnesses'].append(row)
    return result
