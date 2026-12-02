"""Explain line capacity without changing typography, gates or source evidence.

The intrinsic advance is measured at the accepted font, not an estimate of the
source font. A line wider than its group is a necessary-condition failure for
reproducing that line in that group, not proof that the font is the only cause.
"""
import math


def classify(*, advance, content_width, group_width, source_text_exact, observed_extra_lines):
    values=(advance,content_width,group_width)
    if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0 for v in values):
        return 'insufficient_measurement'
    if not source_text_exact:
        return 'text_mismatch_requires_source_review'
    # One CSS pixel is measurement rounding tolerance, not a layout pass margin.
    if advance>group_width+1:
        return 'source_line_cannot_fit_group_at_accepted_font'
    if advance>content_width+1:
        return 'current_content_track_too_narrow'
    if observed_extra_lines:
        return 'line_break_or_other_layout_cause_unresolved'
    return 'no_intrinsic_width_shortfall'
