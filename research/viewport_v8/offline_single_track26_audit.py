"""Read-only evidence audit and new report for saved-output gutter repair20."""
from copy import deepcopy
import math
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now

B = ROOT/'outputs/viewport-v8-repair-ablation-20261105/offline-single-track26'
N = B.parent/'fixed20-within-model-study-18-inputbinding1'
VISUAL_NOTES = {'case-3-page327': 'Ticket row shifts slightly down. Buttons remain occluded by rating panel; rating and synopsis layouts remain wrong; bottom tabs remain absent.', 'case-11-page2': 'Lower brand row shifts slightly. Wrapped service labels, oversized typography, alphabet rail crowding and lower listing displacement remain.', 'case-12-page177': 'Small shifts to search and greeting rows. Missing dim overlay, white folder text and incorrect notice wrapping/toolbar positions remain.', 'case-13-page2': 'Brand/listing section shifts slightly vertically. Typography and vehicle placeholder footprints differ from source; this does not establish whole-page quality.', 'case-16-page327': 'Ticket row shifts slightly down on axis-repaired baseline. Buttons remain occluded; synopsis and rating still wrong. Existing tab repair remains visible.', 'case-19-page2': 'Vertical brand-row shift on horizontal-gutter candidate. Existing service-label wrapping and lower listing/navigation crowding remain.', 'case-20-page177': 'Search and greeting shifts on horizontal-gutter candidate. Overlay shading, folder text, notice wrapping and toolbar positions remain incorrect.', 'case-21-page2': 'Brand/listing section vertical shift on horizontal-gutter candidate. Text scale and source component footprints still differ.', 'case-22-page327': 'Ticket row shifts down on gutter-repaired baseline. Improved bottom tabs are inherited; occluded buttons, rating and synopsis defects remain.'}


def audit():
    regression = read(B/'REGRESSION.json')
    rendering = read(B/'RENDER_RESULTS.json')['rows']
    metrics = read(B/'metrics/RESULTS.json')
    assert len(regression['cases']) == 23
    changed = {Path(r['candidate']).name for r in regression['cases'] if r['changes']}
    assert changed == {r['case'] for r in rendering} == set(VISUAL_NOTES)
    assert len(metrics['rows']) == 18 and metrics['new_api_calls'] == 0
    frozen = read(N/'FREEZE.json')
    assert all(sha(p) == h for p, h in frozen.items())
    index = {(r['case'], r['model'], r['arm']): r for r in metrics['rows']}
    assert len(index) == 18
    rows = []
    hashes = {}
    for row in rendering:
        case = row['case']; folder = B/case
        proof = read(folder/'PROOF.json')
        local = read(folder/'local.json')
        original = read(Path(row['source'])/'local.json')
        restored = deepcopy(local)
        def undo(node):
            for c in reversed(proof['changes']):
                if node['id'] == c['node']:
                    if c['before_present']: node['style'][c['field']] = c['before']
                    else: node['style'].pop(c['field'])
            for child in node.get('children', []): undo(child)
        for item in restored['locals']: undo(item['root'])
        assert restored == original
        assert all(c['field'] in ('paddingTop','paddingBottom','alignItems','justifyContent') for c in proof['changes'])
        old_path = Path(row['baseline_render_folder'])/'render/GeneratedScreen.json'
        new_path = Path(row['candidate_render_folder'])/'render/GeneratedScreen.json'
        old, new = read(old_path), read(new_path)
        assert new['typechecked'] and not new['pageErrors']
        before = {n['id']:n for n in old['diagnostics']['dslGeometry']}
        after = {n['id']:n for n in new['diagnostics']['dslGeometry']}
        assert before.keys() == after.keys()
        assert all(before[k]['text'] == after[k]['text'] for k in before)
        assert all(all(before[k]['css'].get(f) == after[k]['css'].get(f) for f in ('fontSize','lineHeight')) for k in before)
        all_sizes_equal=all((before[k]['box'][2]-before[k]['box'][0],before[k]['box'][3]-before[k]['box'][1])==(after[k]['box'][2]-after[k]['box'][0],after[k]['box'][3]-after[k]['box'][1]) for k in before)
        assert all_sizes_equal
        widths = []
        for solution in proof['solutions']:
            for e in [{'node':solution['node']}]:
                key = e['node']
                a, b = before[key]['box'], after[key]['box']
                assert a[2]-a[0] == b[2]-b[0]
                assert a[3]-a[1] == b[3]-b[1]
                widths.append({'node':key,'width_before':a[2]-a[0],'width_after':b[2]-b[0],'height_before':a[3]-a[1],'height_after':b[3]-b[1]})
        scores = {}
        for arm in ('baseline','source_single_track'):
            m = index[case,row['model'],arm]
            assert m['page'] == row['page'] and len(m['metrics']) == 14
            assert all(isinstance(v,(int,float)) and math.isfinite(v) for v in m['metrics'].values())
            image = Path(m['render_folder'])/'render/GeneratedScreen.png'
            assert sha(image) == m['image_sha256']
            scores[arm] = m['metrics']
            hashes[str(image)] = sha(image)
        delta = {k:scores['source_single_track'][k]-scores['baseline'][k] for k in scores['baseline']}
        rows.append({**row, 'scores':scores, 'candidate_minus_baseline':delta,
            'exact_payload_undo_pass':True,'same_rendered_node_ids_and_text':True,
            'all_rendered_node_sizes_exactly_equal':all_sizes_equal,'same_rendered_font_size_line_height':True,'fixed_child_size_checks':widths,
            'targeted_visual_review':VISUAL_NOTES[case], 'whole_page_visual_acceptance':False,
            'visual_review_contact':str(folder/'REVIEW_CONTACT.png')})
        if case not in ('case-11-page2','case-12-page177','case-19-page2','case-20-page177'):
            from PIL import Image,ImageChops
            current=Image.open(new_path.with_suffix('.png')).convert('RGB')
            prior=Image.open(B.parent/'offline-single-track22'/case/'evaluation/render/GeneratedScreen.png').convert('RGB')
            assert ImageChops.difference(current,prior).getbbox() is None
        for p in (folder/'PROOF.json',folder/'local.json',folder/'SOURCE.json',old_path,new_path,folder/'REVIEW_CONTACT.png'):
            hashes[str(p)] = sha(p)
    for p in (B/'REGRESSION.json',B/'RENDER_RESULTS.json',B/'metrics/RESULTS.json',N/'PROTOCOL.json',N/'FREEZE.json'):
        hashes[str(p)] = sha(p)
    result = {'created':now(),'status':'offline_candidate_evidence_complete_not_promoted',
        'saved_input_regressions':23,'changed_cases_all_rendered_and_scored':9,
        'scored_rows':18,'metrics_per_row':14,'new_api_calls':0,'rows':rows,'bindings':hashes,
        'failed_versions_preserved':[str(B.parent/v/'AUDIT_STOP.v1.json') for v in ('offline-single-track22','offline-single-track25')],'frozen_study_unchanged':True,'not_new_first_generations':True,'model_pooling':False,
        'limits':['Nine saved-output comparisons across three page IDs, not nine new pages or manual acceptance of all20.',
                  'All nine candidates still fail full source-anchor acceptance; whole-page issue and spot-label counts do not improve.',
                  'Pixel, OCR and boundary metrics disagree on some changes; no composite or score-selected adoption.',
                  'Node text preservation does not prove all source content is visible: existing clipping and occlusion remain.']}
    assert not (B/'AUDIT_REPORT.json').exists()
    save(B/'AUDIT_REPORT.json',result)
    lines = ['Offline single-track vertical placement26', '',
        '23 fixed saved inputs, 9 changed cases, 18 baseline/candidate rows with14 metrics. Zero API calls. All nine contacts reviewed for layout; no whole-page acceptance. Only three page IDs recur across historical variants.', '',
        'Exact undo, node IDs/text/fonts/line heights and moved child width/height checked. Whole-page issue counts and spot-label pass counts are unchanged in all nine pairs. No first-generation improvement is demonstrated.', '']
    for r in rows:
        assert r['original_issues']==r['candidate_issues']
        assert r['original_label_passes']==r['candidate_label_passes']
        a,b=r['scores']['baseline'],r['scores']['source_single_track']
        lines.append(f"{r['case']} / {r['model']}: SSIM {a['ssim_rgb_fullframe_v1']:.6f} -> {b['ssim_rgb_fullframe_v1']:.6f}; LPIPS {a['lpips_alex_v01']:.6f} -> {b['lpips_alex_v01']:.6f}; text-box IoU {a['text_box_iou_coverage']:.6f} -> {b['text_box_iou_coverage']:.6f}. {r['targeted_visual_review']}")
    lines += ['', 'This candidate is not promoted into the frozen study. Source327 cast group has no assigned OCR; no guessed correction is applied. Existing typography, capacity and source interpretation defects need first-output work.']
    (B/'REPORT.txt').write_text('\n'.join(lines)+'\n')
    print({'saved_inputs':23,'changed_cases':9,'score_rows':18,'frozen_files_verified':len(frozen)})


if __name__ == '__main__': audit()
