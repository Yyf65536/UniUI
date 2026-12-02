"""Opt-in protection for unsupported nested text-frame refitting.

Span/pixel text fitters currently update the outer frame, not an existing inner
textBox. Preserve those text leaves until a joint, source-supported fitter is
available; never clamp away evidence. Button fitting has its own inner-frame rule.
"""
CONTRACT = "preserve_explicit_text_frame_v1"


def validate_contract(value):
    if value not in (None, CONTRACT):
        raise ValueError("UNKNOWN_SOURCE_TEXT_FRAME_GUARD_CONTRACT")


def preserve_explicit_text_frame(node, contract):
    validate_contract(contract)
    return contract == CONTRACT and node.get("type") == "text" and "textBox" in node.get("properties", {})
