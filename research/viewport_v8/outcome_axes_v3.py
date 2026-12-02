"""Versioned reporting correction for asymmetric per-metric missingness.

The frozen v2 arithmetic remains intact. Its paired differences already use
both-finite pairs, but its two displayed means can use different subsets of
the common renderable pages. Here all three paired numbers share the exact
same per-metric page set. Generation, metrics and conformance are unchanged.
"""
import math
import statistics
from .outcome_axes_v2 import summarize as previous


def summarize(rows, pages, models, arms, metric_names):
    result = previous(rows, pages, models, arms, metric_names)
    cells = {(r['model'], r['page'], r['arm']): r for r in rows}
    for model in models:
        for other, pair in result['models'][model]['pairs'].items():
            for label in ('common_evaluable', 'common_strict'):
                section = pair[label]
                section['common_page_available_value_means'] = {
                    'full': section['full_means'], 'other': section['other_means'],
                    'interpretation': 'Per-arm available values on common pages; not necessarily paired per metric.',
                }
                full_means, other_means, metric_sets = {}, {}, {}
                for name in metric_names:
                    common = []
                    for page in section['pages']:
                        values = [cells[model, page, arm]['metrics'][name] for arm in ('full', other)]
                        if all(type(v) in (int, float) and math.isfinite(v) for v in values):
                            common.append(page)
                    a = [cells[model, p, 'full']['metrics'][name] for p in common]
                    b = [cells[model, p, other]['metrics'][name] for p in common]
                    full_means[name] = {'mean': statistics.fmean(a) if a else None, 'n': len(a)}
                    other_means[name] = {'mean': statistics.fmean(b) if b else None, 'n': len(b)}
                    metric_sets[name] = {'pages': common, 'n': len(common),
                                        'excluded_page_n': section['n'] - len(common)}
                    difference = section['paired_full_minus_other'][name]
                    assert difference['n'] == len(common)
                    if common:
                        assert math.isclose(full_means[name]['mean'] - other_means[name]['mean'],
                                            difference['mean'], rel_tol=1e-10, abs_tol=1e-10)
                section['full_means'] = full_means
                section['other_means'] = other_means
                section['paired_metric_sets'] = metric_sets
    result['reporting_revision'] = {
        'version': 'outcome_axes_v3', 'previous': 'outcome_axes_v2',
        'reason': 'Paired displayed means must use the same both-finite metric/page pairs as paired differences.',
        'original_per_arm_means_and_counts_unchanged': True,
        'original_paired_differences_unchanged': True,
        'original_common_page_sets_unchanged': True,
        'generation_metric_or_acceptance_changes': False,
    }
    return result
