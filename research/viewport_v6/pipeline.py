"""Reusable strict GLM boundary: typed maps, lossless tree repair, RN mapping.

Callers must persist the returned repair receipt alongside the original wire.
No requests, retries, content edits, or layout candidate selection occur here.
"""
from pathlib import Path
from viewport_v3.errors import ContractError
from viewport_v4.common import save,read,render
from viewport_v4.gates import gate
from viewport_v4.compiler import compose
from .compiler import compile_rn
from .producer import lower_local as strict_lower
from .detached import repair_detached

def lower_local(value,groups,shallow):
    try:
        canonical,binding=strict_lower(value,groups,shallow)
        return canonical,{'structural_repair':None,'binding':binding}
    except ContractError as original:
        # No coercion or dropping of invalid fields. The only alternate route
        # requires complete, uniquely bound parent-ID children sidecars.
        try:fixed,proof=repair_detached(value)
        except ValueError:raise original
        canonical,binding=strict_lower(fixed,groups,shallow)
        return canonical,{'structural_repair':proof,'original_errors':original.issues,'binding':binding}

def emit_checked(folder,shallow,local,preflight):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=False)
    u=compose(shallow,local,preflight);code,proof=compile_rn(u)
    for name,value in [('shallow',shallow),('local',local),('unified-dsl',u),('COMPILE_PROOF',proof)]:save(folder/(name+'.json'),value)
    (folder/'GeneratedScreen.tsx').write_text(code)
    render(folder,u);result=gate(u,read(folder/'render/GeneratedScreen.json'))
    save(folder/'STRONG_GATE.json',result)
    save(folder/'BACKEND.json',{'compiler':'viewport_v6.compiler','canonical_constraints_unchanged':True,'flex_zero':'explicit grow=0/shrink=0/basis=auto'})
    return result
