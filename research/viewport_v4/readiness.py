"""Fail-closed promotion gate: geometry is insufficient for cross-model rollout."""
from .common import OUT,read,save

def evaluate(rows,content_reviews):
    expected={'373','21','159','129','2','177'}
    if {r['page'] for r in rows}!=expected or len(rows)!=6:raise ValueError('FIXED_COHORT_COVERAGE')
    geometry=all(r['geometry_passed'] for r in rows)
    content=all(content_reviews.get(p,{}).get('complete') is True for p in expected)
    return {'fixed_pages':sorted(expected),'geometry_passed':sum(r['geometry_passed'] for r in rows),
            'geometry_denominator':6,'source_content_complete_verified':sum(content_reviews.get(p,{}).get('complete') is True for p in expected),
            'source_content_denominator':6,'legacy_allowed':geometry and content,
            'reason':'source representation/content completeness remains unresolved' if not content else 'all gates passed' if geometry else 'geometry failure',
            'content_reviews':content_reviews,
            'legacy_cells':[{'model':m,'page':p,'status':'not_run','failure':False,'score':None} for m in ['glm-5.3-flash','deepseek-v4.1-flash'] for p in sorted(expected)]}
