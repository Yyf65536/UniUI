"""Finalize an already rendered local capture; never rerun model or renderer."""
import numpy as np
from PIL import Image
from viewport_v4.common import ROOT,read,save,sha,now

N=ROOT/'outputs/viewport-v8-repair-ablation-20261105/fixed20-within-model-study-18-inputbinding1'
B=N/'common-measurement-isolated-1'


def run():
    assert read(B/'PROGRESS.json')['status']=='stopped_local_error'
    assert read(B/'STOP.json')['error']=='DIAGNOSTIC_CAPTURE_CHANGED_PIXELS'
    plan=read(B/'PLAN.json')['rows'];rows=read(B/'ROWS.json')
    keys={(r['model'],r['page'],r['arm']) for r in rows}
    rest=[r for r in plan if (r['model'],r['page'],r['arm']) not in keys]
    assert len(rows)==39 and len(rest)==2
    assert {r['arm'] for r in rest}=={'minus_feedback','raw'}
    assert all(r['page']=='2' and r['model']=='glm-5.3-flash' for r in rest)
    assert len({r['artifact'] for r in rest})==len({r['previous_image'] for r in rest})==1
    folder=B/'glm-5.3-flash/page-2/minus_feedback'
    old_image=rest[0]['previous_image'];old_path=__import__('pathlib').Path(old_image).with_suffix('.json')
    new_path=folder/'render/GeneratedScreen.json'
    a,b=read(old_path),read(new_path)
    assert a['browserVersion']==b['browserVersion']
    assert a['typechecked'] and b['typechecked'] and not a['pageErrors'] and not b['pageErrors']
    assert sha(rest[0]['artifact'])==read(folder/'SOURCE_BINDING.json')['sha256']
    checks={k:b['diagnostics'].get(k)==v for k,v in a['diagnostics'].items()}
    assert {'viewport','documentSize','fontStatus','regionGeometry','textGeometry',
            'ownedText','dslGeometry','dslTextFragments'} <= checks.keys()
    assert all(checks.values())
    pa=np.asarray(Image.open(old_image).convert('RGB')).astype(np.int16)
    pb=np.asarray(Image.open(folder/'render/GeneratedScreen.png').convert('RGB')).astype(np.int16)
    yy,xx=np.where(np.any(pa!=pb,axis=2))
    witness={'created':now(),'previous_capture':str(old_path),'previous_capture_sha256':sha(old_path),
        'new_capture':str(new_path),'new_capture_sha256':sha(new_path),
        'original_image':old_image,'original_image_sha256':sha(old_image),
        'new_image_sha256':sha(folder/'render/GeneratedScreen.png'),
        'same_rgb_pixels':False,'changed_pixel_count':int(len(xx)),
        'changed_pixel_bbox':[int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)],
        'maximum_channel_difference':int(np.abs(pa-pb).max()),
        'all_original_diagnostic_fields_equal':checks,
        'node_count':len(a['diagnostics']['dslGeometry']),
        'quality_metrics_use_original_image_only':True,
        'pixel_tolerance_not_introduced':True,
        'geometry_source_anchor_acceptance_thresholds_unchanged':True,
        'new_renders':0,'new_api_calls':0,
        'scope':'Exact diagnostic equivalence permits geometry/control evidence only; visual image equivalence was not achieved.'}
    receipt=folder/'DIAGNOSTIC_EQUIVALENCE.recovery-v4.json';assert not receipt.exists();save(receipt,witness)
    geo=read(folder/'GEOMETRY.json');marks=read(folder/'ANCHORS.json');adm=read(folder/'ADMISSIBILITY.json')
    result={'status':'measured_pending_visual_review','code_admissible':adm['admissible'],
        'typechecked':True,'geometry_pass':geo['geometry_pass'],
        'label_passes':marks['label_passes'],'label_n':marks['label_denominator'],
        'control_passes':marks['control_passes'],'control_n':marks['control_denominator'],
        'anchor_gate_pass':marks['anchor_gate_pass'],'visual_acceptance':None,
        'first_generation_inferred':False,'new_api_calls':0,'source_unchanged':True,
        'admissibility_issues':adm.get('issues',[]),
        'method_conformance_independent_of_render_availability':True,
        'diagnostic_equivalence_receipt':str(receipt),'same_rgb_pixels':False,
        'quality_metrics_use_original_image_only':True}
    resultpath=folder/'RESULT.recovery-v4.json';assert not resultpath.exists();save(resultpath,result)
    for i,cell in enumerate(rest):
        rows.append({k:cell[k] for k in ('model','page','arm')} | {
            'measurement_folder':str(folder),'measurement':result,'measurement_result_receipt':str(resultpath),
            'source_sha256':sha(cell['artifact']),'reused_identical_code_source':i>0})
    assert len(rows)==len(plan)==41
    assert all(sha(p)==h for p,h in read(N/'FREEZE.json').items())
    save(B/'RESULTS.recovery-v4.json',{'rows':rows,'new_api_calls':0,'new_renders':0,
        'original_stop_and_rows_preserved':True,'frozen_files_unchanged':True,'formal_matrix_modified':False,
        'original_verified_prefix_cells':39,'recovered_cells':2,
        'exact_RGB_parity_failed_for_page2_raw_and_minus_feedback':True,
        'diagnostic_equivalence_receipt':str(receipt),
        'quality_metric_images_unchanged':True,'not_new_first_generation':True})
    print('Recovered41cell measurement snapshot with explicit pixel mismatch; zero renders/API')


if __name__=='__main__':run()
