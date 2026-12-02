"""Whole-run continuation paths, never per-page output selection."""
from viewport_v4.common import ROOT, read

def factorial_root(g,c):
    stem=f'html20-ablation-g{g}c{c}'
    candidates=[ROOT/f'outputs/{stem}-recovery-v2-20261110',ROOT/f'outputs/{stem}-recovery-v1-20261110']
    for p in candidates:
        if (p/'RECOVERY_PREPARED.json').exists():
            assert read(p/'PROTOCOL.json')['recovery']['original_failure_retained']
            return p
    return ROOT/f'outputs/{stem}-v2-20261110'

def supplemental_roots():
    return sorted((ROOT/'outputs').glob('html20-ablation-*-recovery-v*-20261110'))+sorted((ROOT/'outputs').glob('html20-ablation-parameter-diagnostic*-20261110'))+sorted((ROOT/'outputs').glob('html20-ablation-balance-diagnostic*-20261110'))+sorted((ROOT/'outputs').glob('html20-ablation-backend-luna-v*-20261110'))

def backend_root(model):
    luna=ROOT/'outputs/html20-ablation-backend-luna-v1-20261110'
    if model=='gpt-5.6-luna' and (luna/'PROTOCOL.json').exists():return luna
    return ROOT/'outputs/html20-ablation-backend-v1-20261110'
