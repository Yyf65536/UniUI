"""Whole-run resolution for the verified funded continuation; no per-page picks."""
from viewport_v4.common import ROOT,read
from . import ablation_paths_v1 as prior

def factorial_root(g,c):
    p=ROOT/f'outputs/html20-ablation-g{g}c{c}-funding-v1-20261110'
    return p if (p/'FUNDING_PREPARED.json').exists() else prior.factorial_root(g,c)

def budget_root():
    p=ROOT/'outputs/html20-ablation-budget-funding-v1-20261110'
    return p if (p/'FUNDING_PREPARED.json').exists() else ROOT/'outputs/html20-ablation-budget-v1-20261110'

def repeat_factorial_root(rep):
    if rep==1:return factorial_root(1,1)
    base=ROOT/f'outputs/html20-ablation-repeats-v1-20261110/repeat-{rep}'
    return base/'factorial-funding-v1' if (base/'factorial-funding-v1/FUNDING_PREPARED.json').exists() else base/'factorial'

def backend_root(model):
    p=ROOT/'outputs/html20-ablation-backend-v2-20261110'
    if model!='gpt-5.6-luna' and (p/'PROTOCOL.json').exists():return p
    return prior.backend_root(model)

def supplemental_roots():
    candidates=prior.supplemental_roots()+list((ROOT/'outputs').glob('html20-ablation-*-funding-v1-20261110'))
    candidates += [ROOT/'outputs/html20-ablation-funding-check-v1-20261110',ROOT/'outputs/html20-ablation-backend-v2-20261110']
    return [p for p in candidates if p.exists()]
