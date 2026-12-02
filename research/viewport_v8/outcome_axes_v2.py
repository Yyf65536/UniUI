"""Fixed-cohort within-model arithmetic: availability and conformance separate."""
import math
import statistics
from collections import Counter


def summarize(rows, pages, models, arms, metric_names):
    assert all(len(x) == len(set(x)) for x in (pages, models, arms, metric_names))
    assert 'full' in arms
    expected = {(m, p, a) for m in models for p in pages for a in arms}
    cells = {}
    for row in rows:
        key = (row['model'], row['page'], row['arm'])
        assert key in expected and key not in cells
        state = row['availability']
        assert state in ('evaluable', 'unavailable', 'not_run')
        if state == 'evaluable':
            assert set(row['metrics']) == set(metric_names)
            assert all(v is None or v == '+Infinity' or type(v) in (int, float) and math.isfinite(v) for v in row['metrics'].values())
            assert type(row['strict_pass']) is bool
        else:
            assert row['metrics'] is None
            assert row['strict_pass'] is None
        assert row['first_generation_evaluable'] in (True, False, None)
        if state == 'not_run':
            assert row['first_generation_evaluable'] is None
        cells[key] = row
    assert cells.keys() == expected, 'complete explicit cell denominator required'

    def finite(v):
        return type(v) in (int, float) and math.isfinite(v)

    def means(items):
        result={}
        for k in metric_names:
            values=[r['metrics'][k] for r in items if finite(r['metrics'][k])]
            result[k]={'mean':statistics.fmean(values) if values else None,'n':len(values),
                'null_n':sum(r['metrics'][k] is None for r in items),
                'positive_infinity_n':sum(r['metrics'][k]=='+Infinity' for r in items)}
        return result

    def differences(full,other):
        result={}
        for k in metric_names:
            pairs=[(x['metrics'][k],y['metrics'][k]) for x,y in zip(full,other)
                if finite(x['metrics'][k]) and finite(y['metrics'][k])]
            result[k]={'mean':statistics.fmean(x-y for x,y in pairs) if pairs else None,'n':len(pairs)}
        return result

    result = {}
    for model in models:
        per_arm = {}
        for arm in arms:
            items = [cells[model, p, arm] for p in pages]
            counts = Counter(r['availability'] for r in items)
            available = [r for r in items if r['availability'] == 'evaluable']
            strict = [r for r in available if r['strict_pass']]
            first_known = [r for r in items if r['first_generation_evaluable'] is not None]
            first_n = sum(r['first_generation_evaluable'] is True for r in items)
            complete = not counts['not_run']
            per_arm[arm] = {
                'planned_n': len(pages), 'evaluable': len(available),
                'unavailable': counts['unavailable'], 'not_run': counts['not_run'],
                'final_evaluable_rate': len(available)/len(pages) if complete else None,
                'first_generation_evaluable_n': first_n,
                'first_generation_known_n': len(first_known),
                'first_generation_evaluable_rate': first_n/len(pages) if len(first_known) == len(pages) else None,
                'strict_pass_n': len(strict),
                'strict_pass_rate': len(strict)/len(pages) if complete else None,
                'evaluable_set_means': means(available), 'strict_set_means': means(strict)}
        pairs = {}
        for other in arms:
            if other == 'full':
                continue
            pair = {}
            for label, predicate in (
                ('common_evaluable', lambda r: r['availability'] == 'evaluable'),
                ('common_strict', lambda r: r['availability'] == 'evaluable' and r['strict_pass'])):
                common = [p for p in pages if all(predicate(cells[model, p, a]) for a in ('full', other))]
                full = [cells[model, p, 'full'] for p in common]
                comparator = [cells[model, p, other] for p in common]
                pair[label] = {'pages': common, 'n': len(common), 'full_means': means(full),
                    'other_means': means(comparator),
                    'paired_full_minus_other': differences(full, comparator)}
            pairs[other] = pair
        result[model] = {'arms': per_arm, 'pairs': pairs}
    return {'models': result, 'models_pooled': False, 'composite_score': None,
            'quality_not_filtered_by_conformance': True,
            'derived_ablations_first_generation_is_not_a_new_generation': True}
