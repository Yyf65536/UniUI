"""Preserve rejected output for the single structural correction; no parsing repair."""
from copy import deepcopy


def build(text, value, issues):
    if not isinstance(text, str):
        raise TypeError('Original model output must be text')
    return {'previous_output': deepcopy(value) if value is not None else text,
            'errors': deepcopy(issues)}
