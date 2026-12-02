"""No API client: validated replay and composition into the frozen RN backend."""
from copy import deepcopy
from viewport_v2 import dsl as legacy
from .errors import ContractError, parse_json, issue
from .contracts import check_shallow, check_local


def validate_text(stage, text, groups, shallow=None):
    value, errors=parse_json(text,stage)
    if errors:return {'valid':False,'value':None,'issues':errors,'normalization':[]}
    if stage=='shallow':return check_shallow(value,groups)
    if stage=='local' and shallow is not None:return check_local(value,shallow,groups)
    raise ValueError('local validation requires a validated shallow plan')


def compose(shallow, local, groups, canvas):
    sh=check_shallow(shallow,groups)
    if not sh['valid']:raise ContractError(sh['issues'])
    lo=check_local(local,sh['value'],groups)
    if not lo['valid']:raise ContractError(lo['issues'])
    unified=legacy.merge(sh['value'],lo['value'],groups,canvas)
    return deepcopy(unified), sh['normalization']


def evidence_binding(groups, canvas):
    return legacy.digest({'groups':groups,'canvas':list(canvas)})


def compile_validated(shallow, local, groups, canvas, *, response_binding):
    expected=evidence_binding(groups,canvas)
    if response_binding!=expected:
        raise ContractError([issue('binding','EVIDENCE_BINDING_MISMATCH','/response_binding',expected,response_binding,
            repair='generate/revalidate against the bound input; never reuse old local output under changed source geometry')])
    unified, normalization=compose(shallow,local,groups,canvas)
    code,proof=legacy.compile_rn(unified)
    return code,proof,normalization
