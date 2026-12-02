"""Keep initial structural validity distinct from eventual render success."""
from collections import Counter
from datetime import datetime,timezone
from itertools import product
from .ablation_paths_v2 import factorial_root, supplemental_roots, budget_root, repeat_factorial_root
from viewport_v4.common import ROOT,read,save
from .image_only_baseline_v1 import MODELS

def main():
    rows=[];issues=[]
    for g,c in product([0,1],repeat=2):
        root=factorial_root(g,c);p=read(root/'PROTOCOL.json');cases=read(p['sources'])
        for m in MODELS:
            for page in p['pages']:
                for arm in ['dsl','html']:
                    counters=Counter();group_rows=[]
                    for group in cases[page]['entry']['preflight']['groups']:
                        folder=root/m/'groups'/page/arm/group['id'];file=folder/'FIRST.json';value=read(file) if file.exists() else dict(status='not_run')
                        status='provider_interrupted' if str(value.get('reason','')).startswith('StopRun:') else 'first_pass_valid' if value['status']=='accepted' and value['attempt']==1 else 'structurally_recovered' if value['status']=='accepted' else value['status'];counters[status]+=1
                        final=read(folder/'FINAL.json') if (folder/'FINAL.json').exists() else {}
                        group_rows.append(dict(group=group['id'],initial=status,physical_calls=value.get('physical_calls'),first_physical_request_valid=status=='first_pass_valid' and value.get('physical_calls')==1,visual_correction_attempted=final.get('correction_attempted',False),visual_correction_valid=final.get('correction_valid'),visual_correction_error=final.get('correction_error')))
                        validation=folder/'v1.VALIDATION.json'
                        if validation.exists():
                            v=read(validation)
                            for issue in v.get('issues',[]):issues.append(dict(g=g,c=c,model=m,page=page,arm=arm,group=group['id'],issue=issue))
                    rows.append(dict(g=g,c=c,model=m,page=page,arm=arm,planned_groups=len(group_rows),counts=dict(counters),first_pass_page_valid=counters['first_pass_valid']==len(group_rows),first_physical_requests_page_valid=all(r['first_physical_request_valid'] for r in group_rows),accepted_page_after_structure=counters['first_pass_valid']+counters['structurally_recovered']==len(group_rows),all_groups_terminal=counters['not_run']+counters['provider_interrupted']==0,groups=group_rows))
    summaries=[]
    for g,c in product([0,1],repeat=2):
        for m in MODELS:
            for arm in ['dsl','html']:
                selected=[r for r in rows if (r['g'],r['c'],r['model'],r['arm'])==(g,c,m,arm)];counts=Counter()
                for r in selected:counts.update(r['counts'])
                summaries.append(dict(g=g,c=c,model=m,arm=arm,planned_pages=20,terminal_pages=sum(r['all_groups_terminal'] for r in selected),first_pass_valid_pages=sum(r['first_pass_page_valid'] for r in selected),first_physical_valid_pages=sum(r['first_physical_requests_page_valid'] for r in selected),accepted_after_structure_pages=sum(r['accepted_page_after_structure'] for r in selected),groups=dict(counts)))
    save(ROOT/'outputs/html20-ablation-suite-20261110/GROUP_VALIDITY.json',dict(updated_utc=datetime.now(timezone.utc).isoformat(),rows=rows,summaries=summaries,first_response_issues=issues,interpretation='Page success requires all required groups. First-pass validity excludes structural correction; length tiers remain one logical generation and all physical attempts are separately accounted. Model visual correction and deterministic final feedback are later stages.'))
    print('VALIDITY',len(rows),'page/arm records',flush=True)

if __name__=='__main__':main()
