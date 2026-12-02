"""Read-only expected DSL-region vs measured DOM geometry checks (not a score)."""
from .geometry_contract import build_geometry_contract


def region_execution_audit(dsl, canvas, diagnostics, tolerance=1):
    contract = build_geometry_contract(dsl, canvas)
    root_id = str(dsl['id'])
    expected = {'uniui-canvas':[0,0,canvas.width,canvas.height]}
    expected.update({'uniui-region-'+n['id']:n['canvas_box'] for n in contract['nodes'] if n['parent']==root_id})
    observed = {}
    for row in diagnostics.get('regionGeometry', []):
        observed.setdefault(row['id'], []).append(row)
    missing, duplicate, mismatched, hidden = [], [], [], []
    for key, box in expected.items():
        rows = observed.get(key, [])
        if not rows: missing.append(key); continue
        if len(rows)!=1: duplicate.append(key); continue
        row = rows[0]
        if not row.get('visible',False): hidden.append(key)
        delta = [round(a-b,3) for a,b in zip(row['box'],box)]
        if len(delta)!=4 or any(abs(v)>tolerance for v in delta):
            mismatched.append({'id':key,'expected_xywh':box,'actual_xywh':row['box'],'delta':delta})
    return {'version':'dsl-region-execution-v1','expected_count':len(expected),
            'missing':missing,'duplicate':duplicate,'mismatched':mismatched,'hidden':hidden,
            'passed':not (missing or duplicate or mismatched or hidden),
            'tolerance_px':tolerance,'dsl_issues':contract['issues'],
            'scope':'Top-level geometry only. Passing does not verify text, leaf layout, chart content, or visual fidelity.'}
