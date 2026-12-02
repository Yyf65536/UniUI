"""Distinguish observed output exhaustion from context errors and invalid DSL.

No inferred token usage, no JSON salvage, no automatic enlarged-budget rerun.
"""
import re


def classify_terminal(requested_output, transport, usage, message=''):
    usage = usage or {}
    details = usage.get('completion_tokens_details') or {}
    completion = usage.get('completion_tokens', usage.get('output_tokens'))
    prompt = usage.get('prompt_tokens', usage.get('input_tokens'))
    result = dict(requested_output_tokens=requested_output,
                  observed_input_tokens=prompt, observed_output_tokens=completion,
                  reasoning_tokens=details.get('reasoning_tokens'),
                  visible_text_tokens=details.get('text_tokens'),
                  finish_reason=transport.get('finish_reason'),
                  actual_context_limit=None, automatic_retry=False)
    if transport.get('finish_reason') == 'length':
        result['phase'] = 'provider_output_incomplete'
        result['cause'] = ('observed_output_cap_reached' if completion == requested_output
                           else 'length_terminal_context_or_provider_limit_unknown')
    elif re.search(r'context_length_exceeded|maximum context length|context window|too many tokens',
                   message, re.I):
        result.update(phase='provider_context_rejected', cause='reported_context_limit')
    elif message == 'CHAT_STREAM_DEADLINE':
        result.update(phase='local_stream_deadline', cause='elapsed_time_limit')
    else:
        result.update(phase='provider_or_transport_error', cause='not_established')
    return result
