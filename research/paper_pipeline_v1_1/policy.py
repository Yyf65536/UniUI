"""One method for every backend; provider routing is separate from the method."""
from types import MappingProxyType

OFFICIAL = 'https://api.openai.com/v1'
LEGACY = 'https://gateway.example.invalid/v1'
MODELS = MappingProxyType({
    'gpt-5.6-luna': (OFFICIAL, ('gpt-5.6-luna',)),
    'gpt-5.6-terra': (OFFICIAL, ('gpt-5.6-terra',)),
    'gpt-6.1-terra': (OFFICIAL, ('gpt-6.1-terra',)),
    'glm-5.3-flash': (LEGACY, ('glm-5.3-flash',)),
    'deepseek-v4.1-flash': (LEGACY, ('deepseek-v4.1-flash', 'deepseek/deepseek-flash', 'deepseek-flash', 'deepseek-v4.1-flash-1017')),
})
SHALLOW_BATCH = 12
LOCAL_BATCH = 3
MAX_OUTPUT_TOKENS = 16384
DEEPSEEK = 'deepseek-v4.1-flash'
DEEPSEEK_DEFAULT_OUTPUT = 32768
DEEPSEEK_MAX_OUTPUT = 393216


def default_output_tokens(model):
    model_policy(model)
    return DEEPSEEK_DEFAULT_OUTPUT if model == DEEPSEEK else MAX_OUTPUT_TOKENS


def validate_output_tokens(model, value):
    model_policy(model)
    if type(value) is not int or (model == DEEPSEEK and not 32768 <= value <= DEEPSEEK_MAX_OUTPUT) or (model != DEEPSEEK and value != MAX_OUTPUT_TOKENS):
        raise ValueError('OUTPUT_BUDGET_OUTSIDE_RELEASE')
    return value


def stream_deadline_seconds(model, value):
    validate_output_tokens(model, value)
    return max(600, ((value + 32767) // 32768) * 600) if model == DEEPSEEK else 600
STRUCTURAL_CORRECTIONS = 1
ARMS = ('full', 'direct_rn', 'raw', 'minus_orientation', 'minus_feedback')
SCHEMA_INSTRUCTION = ('Return exactly one JSON object matching this schema; no prose or Markdown. '
                      'Code strings are allowed only where the schema requests them. JSON SCHEMA:\n')


def model_policy(model):
    if model not in MODELS:
        raise ValueError('MODEL_NOT_IN_FROZEN_RELEASE')
    return MODELS[model]


def check_body(body):
    model_policy(body['model'])
    validate_output_tokens(body['model'], body.get('max_output_tokens'))
    if (body.get('reasoning') != {'effort': 'low'} or body.get('store') is not False):
        raise ValueError('REQUEST_SETTINGS_OUTSIDE_RELEASE')
    if body['text']['format']['type'] != 'json_schema':
        raise ValueError('CANONICAL_SCHEMA_REQUEST_REQUIRED')
