"""Fixed20 per-model saved-output capacity/source-line diagnosis. No calls."""
from pathlib import Path
from copy import deepcopy
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v4.live import ocr_evidence
from .layout_capacity_v1 import diagnose as old
from .layout_capacity_v2 import diagnose

OUT = ROOT/'outputs/viewport-v8-repair-ablation-20261105'
N = OUT/'fixed20-within-model-study-18-inputbinding1'
D = OUT/'offline-capacity35'


def run():
    D.mkdir(exist_ok=False)
    sources=read(N/'SOURCES.json'); audit=read(N/'FINAL_WITHIN_MODEL_AUDIT.v1.json')
    frozen=read(N/'FREEZE.json'); assert all(sha(p)==h for p,h in frozen.items())
    bindings={str(p):sha(p) for p in [N/'SOURCES.json', N/'FINAL_WITHIN_MODEL_AUDIT.v1.json',
        Path(__file__), ROOT/'research/viewport_v8/layout_capacity_v1.py',
        ROOT/'research/viewport_v8/layout_capacity_v2.py', ROOT/'research/viewport_v8/source_context_binding_v1.py']}
    rows=[]
    for row in audit['rows']:
        if row['arm']!='minus_feedback': continue
        model,page=row['model'],row['page'];folder=row.get('render_folder')
        if not folder:
            rows.append({'model':model,'page':page,'status':'unavailable','diagnostic':None});continue
        f=Path(folder); paths=[f/'local.json', f/'STRONG_GATE.json', f/'render/GeneratedScreen.json']
        bindings.update({str(p):sha(p) for p in paths})
        local, gate, capture = (read(p) for p in paths)
        evidence=ocr_evidence(sources[page]); before=deepcopy((local,capture,gate,evidence))
        result=diagnose(local,capture,gate,evidence); previous=old(local,capture,gate)
        assert before==(local,capture,gate,evidence)
        assert len(result['conflicts'])==len(previous['conflicts'])
        for a,b in zip(result['conflicts'],previous['conflicts']):
            assert all(a[k]==v for k,v in b.items()), 'ORIGINAL_DIAGNOSIS_CHANGED'
        assert result['skipped']==previous['skipped']
        rows.append({'model':model,'page':page,'status':'diagnosed','diagnostic':result})
    assert len(rows)==40
    summary={}
    for model in read(N/'PROTOCOL.json')['models']:
        rs=[r for r in rows if r['model']==model]
        conflicts=[c for r in rs if r['diagnostic'] for c in r['diagnostic']['conflicts']]
        unique={(r['page'],t['node']):t for r in rs if r['diagnostic']
                for c in r['diagnostic']['conflicts'] for t in c['source_text_diagnostics']}
        summary[model]={'fixed_pages':20,'available':sum(r['status']=='diagnosed' for r in rs),
            'capacity_conflicts':len(conflicts),'source_bound_text_nodes_in_conflicts':len(unique),
            'extra_line_nodes':sum((t['extra_rendered_lines'] or 0)>0 for t in unique.values())}
    assert all(sha(p)==h for p,h in bindings.items());assert all(sha(p)==h for p,h in frozen.items())
    save(D/'RESULTS.json',{'created':now(),'rows':rows,'summary':summary,'inputs':bindings,
        'all_v1_capacity_and_original_issue_fields_preserved':True,'frozen_hashes_verified':len(frozen),
        'new_api_calls':0,'new_renders':0,'no_dsl_or_score_changes':True,
        'limits':'Source OCR line evidence is not font ground truth. These witnesses do not prove global infeasibility or isolate a model/compiler cause.'})
    print(summary)


if __name__=='__main__':run()
