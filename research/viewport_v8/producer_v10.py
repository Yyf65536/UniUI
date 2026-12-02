"""Prospective field-placement guidance; frozen formal study stays on v9."""
from .producer_v9 import request as previous
from .wire_contract_guide_v1 import attach


def request(model,stage,entry,chunk,images,shallow=None,background=None,repair=None):
    body,bindings=previous(model,stage,entry,chunk,images,shallow,background,repair)
    return (attach(body) if stage=='local' else body),bindings
