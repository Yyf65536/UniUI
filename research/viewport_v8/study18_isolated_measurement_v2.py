"""Bounded local snapshot measurement; no model calls or MATRIX writes.

Only manually reviewed direct code or exact trusted compiler outputs execute.
All methods use the same cloned Expo environment and unchanged evaluator gates.
DSL quality scores retain original images; controls supplements require RGB parity
or exact equality of every original diagnostic field, with explicit mismatch evidence.
"""
import argparse
import os
import traceback
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from viewport_v6.compiler import compile_rn
from .evaluate_artifact_isolated_v4 import evaluate

N = ROOT/'outputs/viewport-v8-repair-ablation-20261105/fixed20-within-model-study-18-inputbinding1'
ISO = N.parent/'offline-divider-axis-19'


def run(dest):
    dest = Path(dest)
    dest.mkdir(parents=True,exist_ok=False)
    sources = read(N/'SOURCES.json')
    gold = read(N/'SOURCE_GOLD.json')['pages']
    frozen = read(N/'FREEZE.json')
    assert all(sha(p) == h for p,h in frozen.items())
    isolation = read(ISO/'ISOLATION.json')
    project = Path(isolation['isolated_project'])
    dep = read(ISO/'DEPENDENCY_PARITY.json')
    assert dep['all_bytes_equal'] and dep['copy'] == str(project)
    assert all(sha(project/p) == h for p,h in dep['files'].items())
    assert all(sha(project/p) == h for p,h in isolation['project_hashes'].items())
    matrix = read(N/'MATRIX.json')
    save(dest/'MATRIX_SNAPSHOT.json',matrix)
    completed = {}
    prior_receipts = {}
    for batch in sorted(N.glob('common-measurement-isolated-*')):
        candidates = [batch/'RESULTS.recovery-v4.json',batch/'RESULTS.json']
        receipt = next((p for p in candidates if p.exists()),None)
        if receipt is None:continue
        prior_receipts[str(receipt)] = sha(receipt)
        for row in read(receipt)['rows']:
            key = (row['model'],row['page'],row['arm'])
            assert key not in completed,'DUPLICATE_PREVIOUS_MEASUREMENT'
            completed[key] = row
    planned = []
    pending_reviews = []
    for cell in matrix:
        key = (cell['model'],cell['page'],cell['arm'])
        if key in completed:
            previous = completed[key]
            artifact = Path(cell['code_path']) if cell['arm']=='direct_rn' else Path(cell['render_folder'])/'GeneratedScreen.tsx'
            assert sha(artifact)==previous['source_sha256']
            continue
        if cell['arm'] == 'direct_rn' and cell.get('code_path'):
            artifact = Path(cell['code_path'])
            review = artifact.parent/'EXECUTION_REVIEW.json'
            if not review.exists():
                pending_reviews.append({k:cell[k] for k in ('model','page','arm')})
                continue
            assert read(review)['source_sha256'] == sha(artifact)
            assert read(review)['execution_review_passed'] is True
            planned.append(dict(cell,artifact=str(artifact),review=str(review),previous_image=None))
        elif cell.get('render_folder'):
            folder = Path(cell['render_folder'])
            artifact = folder/'GeneratedScreen.tsx'
            code,_ = compile_rn(read(folder/'unified-dsl.json'))
            assert code == artifact.read_text(), 'UNREVIEWED_DSL_COMPILER_CHANGE'
            planned.append(dict(cell,artifact=str(artifact),review=None,
                previous_image=str(folder/'render/GeneratedScreen.png')))
    # Direct captures first; stable snapshot order for all DSL arms.
    planned.sort(key=lambda x:x['arm'] != 'direct_rn')
    save(dest/'PLAN.json',{'created':now(),'rows':planned,'pending_execution_review':pending_reviews,
        'new_api_calls':0,'no_code_repair':True,'max_captures':len(planned),
        'protocol_sha256':sha(N/'PROTOCOL.json'),'freeze_sha256':sha(N/'FREEZE.json'),
        'isolated_evaluator':'evaluate_artifact_isolated_v4.py',
        'isolated_evaluator_sha256':sha(ROOT/'research/viewport_v8/evaluate_artifact_isolated_v4.py'),
        'previous_completed_receipts':prior_receipts,
        'dependency_parity_sha256':sha(ISO/'DEPENDENCY_PARITY.json'),
        'original_protocol_and_results_unchanged':True,'metric_and_gate_algorithms_unchanged':True})
    state={'status':'running','pid':os.getpid(),'completed_cells':0,'planned_cells':len(planned),'new_api_calls':0}
    save(dest/'PROGRESS.json',state)
    cache={};rows=[]
    try:
        for cell in planned:
            model,page,arm = cell['model'],cell['page'],cell['arm']
            artifact = Path(cell['artifact'])
            key = (model,page,sha(artifact))
            folder = dest/model/('page-'+page)/arm
            if key in cache:
                cached = cache[key]
                # Reuse exact code and source identity, never selected by score.
                if cell['previous_image']:
                    from PIL import Image,ImageChops
                    a=Image.open(cell['previous_image']).convert('RGB')
                    b=Image.open(Path(cached['measurement_folder'])/'render/GeneratedScreen.png').convert('RGB')
                    same = a.size == b.size and ImageChops.difference(a,b).getbbox() is None
                    if not same:
                        old=read(Path(cell['previous_image']).with_suffix('.json'))
                        new=read(Path(cached['measurement_folder'])/'render/GeneratedScreen.json')
                        assert all(new['diagnostics'].get(k)==v for k,v in old['diagnostics'].items())
                        assert cached['measurement'].get('diagnostic_equivalence_receipt')
                        assert cached['measurement'].get('quality_metrics_use_original_image_only') is True
                result = dict(cached)
                result['reused_identical_code_source'] = True
            else:
                review = cell['review']
                if review is None:
                    review_folder = dest/'compiler-reviews'/model/('page-'+page)
                    review_folder.mkdir(parents=True,exist_ok=True)
                    review = review_folder/(arm+'.json')
                    save(review,{'source_sha256':sha(artifact),'execution_review_passed':True,
                        'basis':'Exact deterministic viewport_v6 compiler output from preserved canonical DSL',
                        'method_conformance_not_implied':True})
                measured = evaluate(artifact,folder,sources[page],gold[page],review,
                    previous_image=cell['previous_image'],expo_dir=project,port=8199)
                result = {'measurement_folder':str(folder),'measurement':measured,
                    'source_sha256':sha(artifact),'reused_identical_code_source':False}
                cache[key] = result
            rows.append({'model':model,'page':page,'arm':arm,**result})
            save(dest/'ROWS.json',rows)
            state['completed_cells'] = len(rows)
            state['current'] = {'model':model,'page':page,'arm':arm}
            save(dest/'PROGRESS.json',state)
            print(model,page,arm,result['measurement']['status'],flush=True)
        assert all(sha(p) == h for p,h in frozen.items())
        state['status']='complete_snapshot'
        save(dest/'RESULTS.json',{'rows':rows,'pending_execution_review':pending_reviews,
            'new_api_calls':0,'frozen_files_unchanged':True,'formal_matrix_modified':False,
            'original_DSL_images_remain_quality_metric_inputs':True,
            'diagnostic_equivalence_exceptions':[r for r in rows if r['measurement'].get('same_rgb_pixels') is False],
            'limits':'Snapshot only; unknown future outputs are not executed; no first-generation inference here'})
    except Exception as exc:
        state['status']='stopped_local_error'
        save(dest/'STOP.json',{'error':str(exc),'traceback':traceback.format_exc(),'new_api_calls':0})
        raise
    finally:
        state['pid']=None
        save(dest/'PROGRESS.json',state)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('dest')
    run(parser.parse_args().dest)
