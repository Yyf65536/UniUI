"""Close only a completely measured, audited development candidate."""
from datetime import datetime,timezone
from pathlib import Path
from viewport_v4.common import read,save,sha


def close(run,review,native,overlaps):
    paths=dict(summary=review/'complete_SUMMARY.json',audit=review/'complete_AUDIT.json',
        proof=review/'REGRESSION_AUDIT.json',selection=run/'SELECTION.json',
        native=native/'SUMMARY.json',overlaps=overlaps/'SUMMARY.json',plan=run/'DEVELOPMENT_PLAN.json')
    d={k:read(v) for k,v in paths.items()}
    assert len(d['summary']['rows'])==300 and not d['summary']['pending']
    assert not d['audit']['inflight'] and d['proof']['status']=='passed'
    assert not d['native']['pending'] and not d['overlaps']['pending']
    expected=sum(r['arm']=='full' and r['render_status']=='rendered' for r in d['summary']['rows'])
    assert d['native']['checked']==expected
    output=run/'CLOSURE.json';assert not output.exists()
    save(output,dict(closed_utc=datetime.now(timezone.utc).isoformat(),status='complete_development20',
        adopted=d['selection']['adopted'],held_out=False,observed_cells=300,
        rendered_cells=sum(r['render_status']=='rendered' for r in d['summary']['rows']),
        metrics_per_render=14,unavailable_metrics=d['proof']['unavailable_metrics'],
        physical_calls_in_ledger=d['audit']['physical_calls_in_run'],new_physical_calls=d['audit']['new_physical_calls'],
        inherited_physical_calls=d['audit']['inherited_physical_calls'],
        native_typechecked=d['native']['checked'],native_typecheck_passed=d['native']['passed'],native_runtime_tested=False,
        wrap_guard_rejections=sum(len(g['changes']) for g in d['proof']['guards']),
        inflight=[],bindings={str(f):sha(f) for f in paths.values()}))
    print(output)


if __name__=='__main__':
    import sys
    close(*(Path(p).resolve() for p in sys.argv[1:]))
