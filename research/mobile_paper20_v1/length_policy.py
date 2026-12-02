"""User-authorized bounded length escalation, separate from transport retries."""
LADDERS = {
    'gpt-5.6-luna': [16384, 32768, 65536, 128000],
    'glm-5.3-flash': [16384, 32768, 65536],
    'deepseek-v4.1-flash': [32768, 65536, 131072, 262144, 393216],
}


def validate_output_tokens(model, value):
    if type(value) is not int or value not in LADDERS[model]:
        raise ValueError('OUTPUT_BUDGET_OUTSIDE_FROZEN_LADDER')
    return value


def stream_deadline_seconds(model, value):
    validate_output_tokens(model, value)
    return max(600, ((value + 32767) // 32768) * 600)


def classify(raw=None, error=None, state=None, cap=None, usage=None):
    raw, state = raw or {}, state or {}
    msg = str(error or '').lower()
    reason = (raw.get('incomplete_details') or {}).get('reason')
    if any(x in msg for x in ('context_length_exceeded', 'maximum context length', 'context window', 'input too long')):
        return 'hard_context_limit'
    if reason in ('content_filter', 'safety') or state.get('finish_reason') == 'content_filter':
        return 'policy_refusal'
    if any(x in msg for x in ('insufficient_quota', 'insufficient balance', 'insufficient_balance', '余额不足', 'invalid_api_key', 'permission', 'unauthorized')):
        return 'credential_balance_permission'
    if reason == 'max_output_tokens' or state.get('finish_reason') == 'length':
        # Responses can use the same terminal reason at the context window.
        # Only observed budget exhaustion authorizes increasing that budget.
        usage = usage or raw.get('usage') or {}
        output = usage.get('output_tokens', usage.get('completion_tokens'))
        if cap is not None and isinstance(output, int) and output >= cap:
            return 'output_length'
        return 'ambiguous_length_or_context'
    if any(x in msg for x in ('max_tokens', 'max_output_tokens')) and any(x in msg for x in ('maximum', 'must be', 'less than', 'unsupported')):
        return 'provider_budget_limit'
    return 'other'
