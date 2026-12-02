"""Read-only evidence audit and new report for saved-output gutter repair20."""
from copy import deepcopy
import math
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now

B = ROOT/'outputs/viewport-v8-repair-ablation-20261105/offline-source-row20'
N = B.parent/'fixed20-within-model-study-18-inputbinding1'
VISUAL_NOTES = {
    'case-1-page159': 'Shortcut horizontal positions improve; featured-deal content remains largely absent from the visible frame, filter-row crowding and restaurant text layout remain. Artwork identity excluded from this judgment.',
    'case-11-page2': 'Service and lower listing rows shift horizontally. Wrapped service labels, crowded right alphabet rail and bottom listing/navigation crowding remain.',
    'case-12-page177': 'Small notice-row horizontal shift; existing notice wrapping, missing dark overlay appearance and toolbar positioning remain. OCR line matching worsens despite preserved rendered text and font settings.',
    'case-13-page2': 'Shortcut and vehicle-grid horizontal positions improve. Font scale, right alphabet rail and lower listing/navigation placement still differ from source.',
    'case-16-page327': 'Bottom tabs now fit horizontally. Want-to-watch/watched buttons remain partly covered by rating panel; rating layout and synopsis wrapping still differ substantially from source.'
}


def audit():
    regression = read(B/'REGRESSION.json')
    rendering = read(B/'RENDER_RESULTS.json')['rows']
    metrics = read(B/'metrics/RESULTS.json')
    assert len(regression['cases']) == 18
    changed = {Path(r['candidate']).name for r in regression['cases'] if r['changes']}
    assert changed == {r['case'] for r in rendering} == set(VISUAL_NOTES)
    assert len(metrics['rows']) == 10 and metrics['new_api_calls'] == 0
    frozen = read(N/'FREEZE.json')
    assert all(sha(p) == h for p, h in frozen.items())
    index = {(r['case'], r['model'], r['arm']): r for r in metrics['rows']}
    assert len(index) == 10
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
        assert all(c['field'] in ('paddingLeft','paddingRight','justifyContent','gap','marginLeft') for c in proof['changes'])
        old_path = Path(row['baseline_render_folder'])/'render/GeneratedScreen.json'
        new_path = Path(row['candidate_render_folder'])/'render/GeneratedScreen.json'
        old, new = read(old_path), read(new_path)
        assert new['typechecked'] and not new['pageErrors']
        before = {n['id']:n for n in old['diagnostics']['dslGeometry']}
        after = {n['id']:n for n in new['diagnostics']['dslGeometry']}
        assert before.keys() == after.keys()
        assert all(before[k]['text'] == after[k]['text'] for k in before)
        assert all(all(before[k]['css'].get(f) == after[k]['css'].get(f) for f in ('fontSize','lineHeight')) for k in before)
        widths = []
        for solution in proof['solutions']:
            for e in solution['horizontal_source_errors']:
                key = e['node']
                a, b = before[key]['box'], after[key]['box']
                assert a[2]-a[0] == b[2]-b[0]
                widths.append({'node':key,'before':a[2]-a[0],'after':b[2]-b[0]})
        scores = {}
        for arm in ('baseline','source_gutters'):
            m = index[case,row['model'],arm]
            assert m['page'] == row['page'] and len(m['metrics']) == 14
            assert all(isinstance(v,(int,float)) and math.isfinite(v) for v in m['metrics'].values())
            image = Path(m['render_folder'])/'render/GeneratedScreen.png'
            assert sha(image) == m['image_sha256']
            scores[arm] = m['metrics']
            hashes[str(image)] = sha(image)
        delta = {k:scores['source_gutters'][k]-scores['baseline'][k] for k in scores['baseline']}
        rows.append({**row, 'scores':scores, 'candidate_minus_baseline':delta,
            'exact_payload_undo_pass':True,'same_rendered_node_ids_and_text':True,
            'same_rendered_font_size_line_height':True,'fixed_child_width_checks':widths,
            'targeted_visual_review':VISUAL_NOTES[case], 'whole_page_visual_acceptance':False,
            'visual_review_contact':str(folder/'REVIEW_CONTACT.png')})
        for p in (folder/'PROOF.json',folder/'local.json',folder/'SOURCE.json',old_path,new_path,folder/'REVIEW_CONTACT.png'):
            hashes[str(p)] = sha(p)
    for p in (B/'REGRESSION.json',B/'RENDER_RESULTS.json',B/'metrics/RESULTS.json',N/'PROTOCOL.json',N/'FREEZE.json'):
        hashes[str(p)] = sha(p)
    result = {'created':now(),'status':'offline_candidate_evidence_complete_not_promoted',
        'saved_input_regressions':18,'changed_cases_all_rendered_and_scored':5,
        'scored_rows':10,'metrics_per_row':14,'new_api_calls':0,'rows':rows,'bindings':hashes,
        'frozen_study_unchanged':True,'not_new_first_generations':True,'model_pooling':False,
        'limits':['Five targeted three-panel reviews, not manual acceptance of all20 pages.',
                  'All five candidates still fail full source-anchor acceptance.',
                  'Pixel, OCR and boundary metrics disagree on some changes; no composite or score-selected adoption.',
                  'Node text preservation does not prove all source content is visible: existing clipping and occlusion remain.']}
    assert not (B/'AUDIT_REPORT.json').exists()
    save(B/'AUDIT_REPORT.json',result)
    lines = ['# Offline source-row repair20 evidence', '',
        '18 saved inputs; all 5 changed cases rendered and scored (10 baseline/candidate rows, 14 metrics each). Zero API calls. Frozen formal study unchanged. These are offline repairs, not new first generations.', '',
        '| Case / model | Whole-page issue records | Target issue records | Label anchors | SSIM RGB ↑ | LPIPS ↓ | Text-box IoU ↑ |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for r in rows:
        a,b = r['scores']['baseline'],r['scores']['source_gutters']
        lines.append(f"| {r['case']} / {r['model']} | {r['original_issues']} → {r['candidate_issues']} | {r['original_target_issues']} → {r['candidate_target_issues']} | {r['original_label_passes']} → {r['candidate_label_passes']} / {r['label_n']} | {a['ssim_rgb_fullframe_v1']:.6f} → {b['ssim_rgb_fullframe_v1']:.6f} | {a['lpips_alex_v01']:.6f} → {b['lpips_alex_v01']:.6f} | {a['text_box_iou_coverage']:.6f} → {b['text_box_iou_coverage']:.6f} |")
    lines += ['', 'Exact undo proves payload/order/leaf-style preservation. Rendered node IDs, text, font sizes, line heights and moved-child widths are unchanged in all five pairs. Existing whole-page defects remain; all five source-anchor gates fail. Two previously geometry-passing outputs remain geometry-passing.', '',
        '327 bottom-tab target issues fall from6 to0, but35 whole-page issue records remain. SSIM decreases while LPIPS and text-box IoU improve. GLM page2 and OpenAI page177 text-box IoU decline. No overall quality or cross-model stability claim is justified.', '']
    for r in rows: lines += [f"- **{r['case']} / {r['model']}**: {r['targeted_visual_review']} [Source / saved / candidate]({r['visual_review_contact']})"]
    lines += ['', f"[All 14 metrics and deltas]({B/'AUDIT_REPORT.json'}) · [Original metric evidence]({B/'metrics/RESULTS.json'})", '',
        'Next: diagnose first-output ownership/capacity and source-position mistakes; retain this candidate outside the running frozen study. Artwork identity is excluded from targeted visual judgments, not silently removed from frozen pixel metrics.', '']
    (B/'REPORT.md').write_text('\n'.join(lines))
    print({'saved_inputs':18,'all_changed_cases':5,'score_rows':10,'frozen_files_verified':len(frozen),'report':str(B/'REPORT.md')})


if __name__ == '__main__': audit()
