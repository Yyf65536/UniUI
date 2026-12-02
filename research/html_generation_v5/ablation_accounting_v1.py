"""Unique physical accounting plus overlapping, explicitly labeled arm costs."""
from pathlib import Path
from datetime import datetime,timezone
from itertools import product
from .ablation_paths_v1 import factorial_root, supplemental_roots, backend_root
from viewport_v4.common import ROOT,read,save
from .ablation_aux_report_v1 import ledger,usage
from .ablation_report_v1 import CONTROLS,OUT
from .image_only_baseline_v1 import MODELS
from .accounting_v2 import account

def reasoning(usage):
    details=usage.get('output_tokens_details') or usage.get('completion_tokens_details') or {}
    return details.get('reasoning_tokens')

def detailed(records):
    row=usage(records);known=[]
    for r in records.values():
        t=r['terminal']
        u=t.get('usage') if t else None
        if isinstance(u,dict) and isinstance(reasoning(u),int):known.append(reasoning(u))
    row.update(reasoning_tokens=sum(known),unknown_reasoning_usage_attempts=len(records)-len(known),request_ids=list(records))
    return row

def main():
    old=read(ROOT/'outputs/html20-through-three-arms20-accounting-v2-20261110.json')
    roots=[Path(p) for p in old['roots']]
    newroots=[ROOT/f'outputs/html20-ablation-{name}-20261110' for name in ['controls-v1','controls-v2','budget-v1','backend-v1','repeats-v1']]+[factorial_root(g,c) for g,c in product([0,1],repeat=2)]+supplemental_roots()
    roots=list(dict.fromkeys(roots+[p for p in newroots if p.exists()]))
    account(roots,OUT/'ALL_PHYSICAL_ACCOUNTING.json')
    mapping=read(CONTROLS/'PRIOR_MAPPING.json');pages=read(CONTROLS/'PROTOCOL.json')['pages'];costs=[]
    budget=ROOT/'outputs/html20-ablation-budget-v1-20261110';backend=ROOT/'outputs/html20-ablation-backend-v1-20261110'
    for model in MODELS:
        for page in pages:
            for arm in ['image_only','raw_perception']:
                file=Path(mapping[arm][model][page]['result_file']);records=ledger(file.parent)
                if arm=='image_only' and model.startswith('deepseek') and page=='1215':
                    original=read(ROOT/'outputs/html20-image-only-full20-20261110/PROTOCOL.json')['result_mapping'][model][page]
                    records.update(ledger(Path(original['result_file']).parent))
                costs.append(dict(model=model,page=page,arm=arm,**detailed(records)))
                records.update(ledger(CONTROLS/model/(arm+'_feedback')/f'page-{page}'))
                costs.append(dict(model=model,page=page,arm=arm+'_feedback',**detailed(records)))
                records.update(ledger(budget/model/(arm+'_budget')/f'page-{page}'))
                costs.append(dict(model=model,page=page,arm=arm+'_budget',**detailed(records)))
            for g,c in product([0,1],repeat=2):
                root=factorial_root(g,c)
                for path,initial,final in [('dsl','raw','generated'),('html','direct_initial','direct_groups')]:
                    records=ledger(root/model/'groups'/page/path)
                    first={k:r for k,r in records.items() if '-geometry-' not in r['start']['logical_call']}
                    costs.append(dict(model=model,page=page,arm=f'g{g}c{c}_{initial}',**detailed(first)))
                    costs.append(dict(model=model,page=page,arm=f'g{g}c{c}_{final}',**detailed(records)))
                    if path=='dsl':
                        costs.append(dict(model=model,page=page,arm=f'g{g}c{c}_full',**detailed(records)))
                        if g==c==1:
                            mapped={**records,**ledger(backend_root(model)/model/f'page-{page}')}
                            costs.append(dict(model=model,page=page,arm='dsl_model_backend',**detailed(mapped)))
    new={};historical_ids={r['request_id'] for r in old['requests']}
    for root in newroots:new.update(ledger(root))
    inherited_ids=set(new)&historical_ids
    new={k:r for k,r in new.items() if k not in historical_ids}
    save(OUT/'ARM_CALL_ACCOUNTING.json',dict(updated_utc=datetime.now(timezone.utc).isoformat(),rows=costs,new_unique_by_model=[dict(model=m,**detailed({k:r for k,r in new.items() if r['start']['model']==m})) for m in MODELS],
        totals_rule='Arms share predecessor receipts and stages. Arm totals overlap and must never be added to obtain physical totals. ALL_PHYSICAL_ACCOUNTING deduplicates request IDs across all historical and new runs.',
        cost_scope='Arm costs cover downstream generation, structural repair, model feedback and mapping only. Cached upstream OCR/UIED, grouping and shallow planning costs are not equalized by this table; historical physical records remain in ALL_PHYSICAL_ACCOUNTING.',
        inherited_historical_ids_in_new_folders=sorted(inherited_ids),latency_rule='Attempt seconds sum provider durations, including known failed-attempt durations. Parallel wall time and CPU rendering are separate; this is not a serial latency or equal-dollar comparison.',billed_cost_usd=None))
    print('ARM_ACCOUNTING',len(costs),'new_unique',len(new),flush=True)

if __name__=='__main__':main()
