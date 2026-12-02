"""Literal-preserving inline color runs. No implicit font/geometry changes."""
import re


def validate_text_runs(text,runs):
    if not isinstance(text,str) or not isinstance(runs,list) or not 2<=len(runs)<=12:
        raise ValueError('INLINE_RUNS_SCHEMA')
    for run in runs:
        if (not isinstance(run,dict) or set(run)!={'text','color'} or
            not isinstance(run['text'],str) or not run['text'] or '\n' in run['text'] or
            not isinstance(run['color'],str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',run['color'])):
            raise ValueError('INLINE_RUN_SCHEMA')
    if ''.join(r['text'] for r in runs)!=text:raise ValueError('INLINE_RUNS_LITERAL_CHANGED')
    return runs
