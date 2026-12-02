"""GLM map-wire diagnostics and explicit geometry budget; no schema relaxation."""
import json
from viewport_v5.map_run_v2 import request as map_request
from viewport_v5.diagnostics import diagnose
from viewport_v5.map_wire import lower_local as lower_map
from viewport_v3.errors import ContractError

def lower_local(value,groups,shallow):
    errors=diagnose(value,groups)
    if errors:raise ContractError(errors)
    return lower_map(value,groups,shallow)

def request(stage,entry,chunk,images,shallow=None,background=None,repair=None):
    body,bindings=map_request(stage,entry,chunk,images,shallow,background,repair)
    if stage=='local':
        body['input'][0]['content'].append({'type':'input_text','text':'''GLM CONTRACT REMINDER: use ordinary typed style maps on ALL nodes, including icons. The node kind already supplies flexDirection, so flexDirection is forbidden. Use paddingLeft and paddingRight (not paddingHorizontal); paddingTop and paddingBottom (not paddingVertical). Numeric margins only: marginLeft:"auto" is forbidden. Use the existing row's justifyContent/alignItems instead where appropriate to the source. No extras property, CSS strings, CSS position, overflow, display, or undeclared fields. Required icon typography is fontSize,lineHeight,color. Do not invent unsupported icon names.
HEIGHT AND WRAPPING BUDGET: available_width and available_height refer to each fixed source group. For each column sum actual wrapped text line heights, max child height per row, padding, margins and gaps. A row containing a thumbnail leaves text width equal to inner width minus thumbnail width minus gap; budget wrapping at that width. A fixed container height does not make overflowing glyphs fit. Keep source typography and all text/controls. Allocate source-appropriate spacing only from the residual height after content; do not use generic card padding=15 or large repeated margins without a budget. Do not reduce font sizes to compensate, crop, hide, truncate, delete, or put a fixed height on Text. Return only the schema object, no budget prose or new properties.'''})
    return body,bindings
