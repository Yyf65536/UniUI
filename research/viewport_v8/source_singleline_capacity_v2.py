"""Separate excessive advance from ambiguous OCR underfill diagnostics.

The original symmetric source-position gate remains unchanged. This prospective
preaccept check cannot infer undersized fonts merely from an oversized OCR box:
neighboring artwork can be included in that box (saved380 count75 example).
"""
from copy import deepcopy
from .source_singleline_capacity_v1 import prepare, evaluate as previous


def evaluate(prepared, measured):
    original=previous(prepared,measured)
    result=deepcopy(original)
    oversize=[];review=[]
    for issue in original['issues']:
        if issue['authored_advance']>issue['source_width']:
            issue=deepcopy(issue);issue['code']='SOURCE_SINGLE_LINE_ADVANCE_EXCEEDS_SOURCE_BOX'
            issue['meaning']='At the proposed font, even the entire source OCR box is too narrow to match a single line within the unchanged edge limit.'
            issue['requires_source_binding_review_before_hard_rejection']=True
            oversize.append(issue)
        else:
            issue=deepcopy(issue);issue['code']='SOURCE_BOX_UNDERFILL_REQUIRES_REVIEW'
            issue['meaning']='The source OCR box may include artwork/spacing or the proposed font may be too small. Width alone does not distinguish these causes.'
            review.append(issue)
    result.update(schema='source-singleline-capacity-v2',issues=oversize,source_binding_review=review,
                  original_symmetric_width_issues=original['issues'],
                  necessary_capacity_pass=None,excessive_advance_detected=bool(oversize),
                  prospective_acceptance_decision=None,full_layout_pass=None,
                  unchanged_symmetric_source_gate=True,
                  limits='Advisory before acceptance; not integrated as an automatic rejection gate. Oversize and underfill evidence remain separate. Source binding and actual render still need verification. Original source-position thresholds and historical outcomes are unchanged.')
    return result
