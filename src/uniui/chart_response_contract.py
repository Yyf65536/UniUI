"""Opt-in response syntax, never infer or repair chart primitives."""
from copy import deepcopy

from .chart_geometry import validate_chart
from .group_checkpoints import digest

CONTRACT = 'explicit_unused_chart_collection_v1'


def validate_config(config):
    contract = config.get('local_chart_response_contract')
    if contract not in (None, CONTRACT):
        raise ValueError('UNKNOWN_CHART_RESPONSE_CONTRACT')
    if contract and (config.get('local_chart_completion_contract') != 'source_split_charts_v1'
                     or config.get('local_response_boundary_contract') != 'source_json_boundary_v1'
                     or config.get('local_coordinate_contract') != 'declared_source_frame_v1'):
        raise ValueError('CHART_RESPONSE_REQUIRES_SPLIT_FRAME_BOUNDARY')
    return contract


def prompt_suffix(kind):
    required = 'polylines' if kind == 'polyline' else 'rects'
    unused = 'rects' if kind == 'polyline' else 'polylines'
    return ('\nEXPLICIT CHART RESPONSE CONTRACT '+CONTRACT+': version must be integer 1. '
            'The '+required+' array is required and nonempty. Only the unused '+unused+
            ' array may be omitted; omission explicitly means an empty array []. '
            'Existing arrays, points, colors and widths are never changed by this default. '
            'No unknown keys, null arrays, invented shapes or malformed JSON are accepted.')


def normalize(response, kind, contract=None):
    if contract is None:
        return response, None  # Preserve the strict legacy caller and its errors.
    if contract != CONTRACT:
        raise ValueError('UNKNOWN_CHART_RESPONSE_CONTRACT')
    if (not isinstance(response, dict) or set(response) != {'source_digest', 'leaf_id', 'chartGeometry'}
            or kind not in ('polyline', 'vertical_bars')):
        raise ValueError('EMPTY_COLLECTION_RESPONSE_SCHEMA')
    value = deepcopy(response); chart = value['chartGeometry']
    required = 'polylines' if kind == 'polyline' else 'rects'
    unused = 'rects' if kind == 'polyline' else 'polylines'
    if (not isinstance(chart, dict) or type(chart.get('version')) is not int
            or chart['version'] != 1 or set(chart) not in
            ({'version', required}, {'version', 'polylines', 'rects'})
            or not isinstance(chart.get(required), list) or not chart[required]):
        raise ValueError('EMPTY_COLLECTION_NOT_UNUSED_OMISSION')
    added = []
    if unused not in chart:
        chart[unused] = []; added = ['chartGeometry.'+unused]
    validate_chart(chart)
    return value, {'schema': CONTRACT, 'kind': kind,
        'source_response_digest': digest(response), 'normalized_response_digest': digest(value),
        'added_empty_fields': added, 'existing_primitives_unchanged': True,
        'policy': 'Only an explicitly unused collection defaults to empty. No inferred geometry, '
                  'style conversion, source correction, extra retry or old-score recovery.'}


def schema_facts(response):
    chart = response.get('chartGeometry') if isinstance(response, dict) else None
    keys = sorted(chart) if isinstance(chart, dict) else []
    return {'observed_chart_keys': keys,
            'missing_chart_keys': sorted({'version', 'polylines', 'rects'}-set(keys)),
            'unknown_chart_keys': sorted(set(keys)-{'version', 'polylines', 'rects'}),
            'observed_chart_type': type(chart).__name__}
