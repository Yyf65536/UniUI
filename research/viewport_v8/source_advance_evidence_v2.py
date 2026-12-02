"""Prompt adapter: preserve v1 source cache, expose group-local coordinates."""
from copy import deepcopy
import math
from .source_advance_evidence_v1 import validated_chunk as previous,REFERENCE_STYLES


def validated_chunk(entry,chunk,evidence):
    result=deepcopy(previous(entry,chunk,evidence))
    for group in chunk:
        x,y=group['box'][:2]
        for row in result[group['id']]:
            assert all(not isinstance(r['advance_css_px'],bool) and math.isfinite(r['advance_css_px'])
                       for r in row['reference_advances'])
            box=row.pop('source_box_xyxy')
            row['source_box_local_xyxy']=[box[0]-x,box[1]-y,box[2]-x,box[3]-y]
            row['source_line_width_css_px']=box[2]-box[0]
    return result
