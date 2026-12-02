"""Join actual common captures and scores; preserve all200 cells and pending states."""
import math
import statistics
from pathlib import Path
from PIL import Image,ImageChops
from viewport_v4.common import read,save,sha,now
from .study18_snapshot import collect as previous
from .study20_v2 import N


def collect():
    snapshot=previous()
    lookup={(r['model'],r['page'],r['arm']):r for r in snapshot['rows']}
    for row in snapshot['rows']:
        row.update(measured_availability='not_run' if row['availability']=='not_run' else 'pending',
            automated_conformance_pass=None,common_measurement=None)
        if row['availability']=='unavailable':row['measured_availability']='unavailable'
    for batch in sorted(N.glob('common-measurement-isolated-*')):
        resultfile=batch/'RESULTS.json'
        if (batch/'RESULTS.recovery-v4.json').exists():resultfile=batch/'RESULTS.recovery-v4.json'
        if not resultfile.exists():continue
        plan=read(batch/'PLAN.json');planrows={(r['model'],r['page'],r['arm']):r for r in plan['rows']}
        assert plan['protocol_sha256']==sha(N/'PROTOCOL.json')
        assert plan['freeze_sha256']==sha(N/'FREEZE.json')
        evaluator=plan.get('isolated_evaluator','evaluate_artifact_isolated_v3.py')
        assert evaluator in ('evaluate_artifact_isolated_v3.py','evaluate_artifact_isolated_v4.py')
        assert sha(Path(__file__).parent/evaluator)==plan['isolated_evaluator_sha256']
        scorefile=batch/'direct-metrics/RESULTS.json'
        scores={}
        if scorefile.exists():
            for p,h in read(scorefile.parent/'PROTOCOL.json')['inputs'].items():assert sha(p)==h
            scores={(r['model'],r['page'],r['arm']):r for r in read(scorefile)['rows']}
        for measured in read(resultfile)['rows']:
            key=(measured['model'],measured['page'],measured['arm']);row=lookup[key]
            assert row['common_measurement'] is None,'DUPLICATE_MEASUREMENT_INSPECT'
            bound=planrows[key];artifact=Path(bound['artifact']);folder=Path(measured['measurement_folder'])
            assert sha(artifact)==measured['source_sha256']
            assert (Path(row['code_path']) if row['arm']=='direct_rn' else Path(row['render_folder'])/'GeneratedScreen.tsx')==artifact
            result=read(Path(measured.get('measurement_result_receipt',folder/'RESULT.json')));assert result==measured['measurement']
            row['common_measurement']={'folder':str(folder),'receipt':str(resultfile),'receipt_sha256':sha(resultfile),'result':result}
            if result['status']=='render_failed':
                assert row['arm']=='direct_rn' and row['metrics'] is None
                row.update(measured_availability='unavailable',metric_status='unavailable_no_render',
                    first_generation_evaluable=False)
                continue
            capture=read(folder/'render/GeneratedScreen.json')
            assert capture['typechecked'] and not capture['pageErrors']
            if row['arm']=='direct_rn':
                score=scores.get(key)
                if score:
                    assert score['image_sha256']==sha(folder/'render/GeneratedScreen.png')
                    assert len(score['metrics'])==14
                    row.update(metrics=score['metrics'],metric_receipt=str(scorefile),metric_receipt_sha256=sha(scorefile),
                        image_sha256=score['image_sha256'],metric_status=score['measurement_status'])
                row['first_generation_evaluable']=bool(row['first_response_wrapper_valid'])
            else:
                old=Path(row['render_folder'])/'render/GeneratedScreen.png';new=folder/'render/GeneratedScreen.png'
                a,b=Image.open(old).convert('RGB'),Image.open(new).convert('RGB')
                same=a.size==b.size and ImageChops.difference(a,b).getbbox() is None
                if not same:
                    witness=read(Path(result['diagnostic_equivalence_receipt']))
                    assert witness['quality_metrics_use_original_image_only'] is True
                    assert witness['same_rgb_pixels'] is False
                    assert witness['previous_capture_sha256']==sha(old.with_suffix('.json'))
                    assert witness['new_capture_sha256']==sha(new.with_suffix('.json'))
                    original_capture,new_capture=read(old.with_suffix('.json')),read(new.with_suffix('.json'))
                    assert all(new_capture['diagnostics'].get(k)==v for k,v in original_capture['diagnostics'].items())
                if row['metrics'] is not None:assert row['image_sha256']==sha(old)
            row.update(measured_availability='evaluable',
                automated_conformance_pass=bool(result['code_admissible'] and result['geometry_pass'] and result['anchor_gate_pass']))
    protocol=read(N/'PROTOCOL.json');paired=[]
    for model in protocol['models']:
        for other in protocol['arms']:
            if other=='full':continue
            pages=[p for p in protocol['pages'] if all(lookup[model,p,a]['metrics'] is not None for a in ['full',other])]
            if not pages:continue
            names=list(lookup[model,pages[0],'full']['metrics'])
            values={}
            for name in names:
                valid=[p for p in pages if all(type(lookup[model,p,a]['metrics'][name]) in (int,float)
                    and math.isfinite(lookup[model,p,a]['metrics'][name]) for a in ['full',other])]
                a=[lookup[model,p,'full']['metrics'][name] for p in valid]
                b=[lookup[model,p,other]['metrics'][name] for p in valid]
                values[name]={'pages':valid,'n':len(valid),'full_mean':statistics.fmean(a) if a else None,
                    'other_mean':statistics.fmean(b) if b else None,
                    'paired_full_minus_other_mean':statistics.fmean(x-y for x,y in zip(a,b)) if a else None}
            paired.append({'model':model,'other_arm':other,'common_scored_pages':pages,'n':len(pages),'metrics':values})
    snapshot.update(status='live200_measured_snapshot_not_final_rates',paired_available_metrics=paired,
        automated_conformance_definition='code_admissible AND geometry_pass AND anchor_gate_pass; not human visual acceptance',
        new_api_calls=0,new_renders=0,formal_matrix_modified=False)
    return snapshot


if __name__=='__main__':
    result=collect();folder=N/'measured-evidence-snapshots';folder.mkdir(exist_ok=True)
    path=folder/(now().replace(':','-')+'.json');save(path,result)
    print('Saved',path)
    print('Actual common measurements',sum(r['common_measurement'] is not None for r in result['rows']))
