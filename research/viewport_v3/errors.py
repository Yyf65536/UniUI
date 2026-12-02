"""Structured errors shared by preflight, parser, schema, and composition."""
import json
import math


def pointer(parts):
    return ''.join('/' + str(p).replace('~', '~0').replace('/', '~1') for p in parts)


def issue(stage, code, path, expected, actual, **details):
    def safe(value):
        if isinstance(value,float) and not math.isfinite(value):return repr(value)
        if isinstance(value,dict):return {str(k):safe(v) for k,v in value.items()}
        if isinstance(value,(list,tuple)):return [safe(v) for v in value]
        return value
    return dict(stage=stage, code=code, path=path, expected=safe(expected),
                actual=safe(actual), **safe(details))


class ContractError(ValueError):
    def __init__(self, issues):
        self.issues = issues
        super().__init__(json.dumps(issues, ensure_ascii=False, allow_nan=False))


def parse_json(text, stage):
    """No guessed repairs, duplicate-key overwrite, NaN or Infinity acceptance."""
    class Pairs(list):
        pass
    def constant(value):
        raise ValueError(value)
    try:
        parsed = json.loads(text, object_pairs_hook=Pairs, parse_constant=constant)
    except json.JSONDecodeError as exc:
        return None, [issue(stage, 'JSON_SYNTAX', '', 'complete valid JSON', exc.msg,
                            line=exc.lineno, column=exc.colno, offset=exc.pos,
                            context=text[max(0, exc.pos-60):exc.pos+60])]
    except ValueError as exc:
        return None, [issue(stage, 'JSON_NONFINITE', '', 'finite JSON number', str(exc))]
    errors = []
    def decode(value, path):
        if isinstance(value, Pairs):
            obj = {}
            for key, child in value:
                if key in obj:
                    errors.append(issue(stage, 'JSON_DUPLICATE_KEY', pointer(path+[key]),
                                        'unique object key', key))
                obj[key] = decode(child, path+[key])
            return obj
        if isinstance(value, list):
            return [decode(v, path+[i]) for i, v in enumerate(value)]
        return value
    value = decode(parsed, [])
    return (None if errors else value), errors
