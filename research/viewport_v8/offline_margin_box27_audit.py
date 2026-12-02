"""Audit all saved inputs and all changed cases, including adverse outcomes."""
from copy import deepcopy
import math
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha,now
B=ROOT/'outputs/viewport-v8-repair-ablation-20261105/offline-margin-box27'
N=B.parent/'fixed20-within-model-study-18-inputbinding1'


def audit():
    regression=read(B/'REGRESSION.json');measurements=read(B/'RENDER_RESULTS.json')['rows'];metric=read(B/'metrics/RESULTS.json')
    assert regression['fixed_denominator']==20 and len(regression['cases'])==18 and len(regression['unavailable_pages'])==2
    assert len(measurements)==2 and len(metric['rows'])==6
    scores={(r['page'],r['arm']):r for r in metric['rows']};rows=[];hashes={}
    for c in regression['cases']:
        folder=Path(c['candidate']);before=read(Path(c['source'])/'local.json');after=read(folder/'local.json');proof=read(folder/'PROOF.json')
        undo=deepcopy(after)
        def walk(node):
            for change in proof['changes']:
                if node['id']==change['node']:
                    assert change['field']=='width' and node['kind'] in ('row','column') and change['before']=='100%'
                    node['style']['width']=change['before']
            for child in node.get('children',[]):walk(child)
        for g in undo['locals']:walk(g['root'])
        assert undo==before
        if not c['changes']:assert after==before
        for f in (folder/'local.json',folder/'PROOF.json',folder/'INPUT_BINDING.json'):hashes[str(f)]=sha(f)
    notes={'273':'Card horizontal boundaries and interior spacing are retained, unlike frozen full feedback. Second fund remains too low, the month-change labels still wrap, lower text approaches the bottom navigation, and source typography differs. No whole-page acceptance.',
           '21':'Small width corrections in other-business rows do not resolve crowded upper cards or wrong panel appearance. Source text-box IoU decreases slightly from baseline. Frozen full remains better on the shown pixel/perceptual metrics. No whole-page acceptance.'}
    for r in measurements:
        folder=B/r['case'];proof=read(folder/'PROOF.json');before=read(Path(r['baseline_render_folder'])/'render/GeneratedScreen.json');after=read(Path(r['candidate_render_folder'])/'render/GeneratedScreen.json')
        assert after['typechecked'] and not after['pageErrors']
        a={x['id']:x for x in before['diagnostics']['dslGeometry']};b={x['id']:x for x in after['diagnostics']['dslGeometry']}
        assert a.keys()==b.keys() and all(a[k]['text']==b[k]['text'] for k in a)
        assert all(a[k]['css'].get(f)==b[k]['css'].get(f) for k in a for f in ('fontSize','lineHeight'))
        widths=[]
        for change in proof['changes']:
            node=b[change['node']];width=node['box'][2]-node['box'][0]
            assert width==change['after']
            left,right=change['parent_content_box_x'];ml,mr=change['preserved_horizontal_margins']
            assert node['box'][0]>=left+ml-1/64 and node['box'][2]<=right-mr+1/64
            widths.append({'node':change['node'],'measured_after':width,'allocated_after':change['after']})
        page_scores={}
        for arm in ('baseline','historical_full','margin_box'):
            m=scores[r['page'],arm];assert len(m['metrics'])==14 and all(type(v) in (float,int) and math.isfinite(v) for v in m['metrics'].values())
            image=Path(m['render_folder'])/'render/GeneratedScreen.png';assert sha(image)==m['image_sha256'];hashes[str(image)]=sha(image);page_scores[arm]=m['metrics']
        rows.append(dict(r,scores=page_scores,exact_undo=True,rendered_node_ids_text_fonts_preserved=True,container_width_checks=widths,visual_review=notes[r['page']],whole_page_visual_acceptance=False))
    frozen=read(N/'FREEZE.json');assert all(sha(p)==h for p,h in frozen.items())
    for f in [B/'REGRESSION.json',B/'RENDER_RESULTS.json',B/'metrics/RESULTS.json']:hashes[str(f)]=sha(f)
    result={'created':now(),'status':'offline_margin_conflict_fixed_partial_layout_only','fixed_pages':20,'available_saved_inputs':18,'unavailable_inputs':regression['unavailable_pages'],
        'unchanged_inputs':16,'changed_cases':2,'changed_containers':5,'new_api_calls':0,'scored_rows':6,'metrics_per_row':14,
        'rows':rows,'bindings':hashes,'frozen_files_verified':len(frozen),'formal_pipeline_changed':False,
        'limits':['Only this specific container allocation conflict is fixed.',
                  'No blanket spacing factor is used in this candidate; a complete replacement feedback sequence is still pending.',
                  'Both pages still fail geometry;21 text-box IoU is slightly worse than baseline.',
                  'This is saved-output development, not first-generation improvement or held-out evaluation.',
                  '273 improves against both saved baseline and historical full on SSIM,LPIPS,text-box IoU; do not pool pages/models or construct a composite.']}
    save(B/'AUDIT_REPORT.json',result)
    lines=['Margin-box27 offline evidence','', '20 fixed GLM pages:18 available saved inputs,2 unavailable.16 unchanged;2 changed with5 container widths. All6 baseline/historical-full/candidate rows scored on14 metrics. No API calls.']
    for r in rows:
        lines += ['',r['page']+': '+r['visual_review'],f"Geometry issue records {r['original_issues']} -> {r['candidate_issues']}; labels {r['original_label_passes']} -> {r['candidate_label_passes']}/{r['label_n']}"]
        for name in r['scores']['baseline']:lines.append(name+': '+', '.join(f"{a}={r['scores'][a][name]}" for a in ('baseline','historical_full','margin_box')))
    lines += ['']+result['limits'];(B/'REPORT.txt').write_text('\n'.join(lines)+'\n')
    print({'inputs':18,'unchanged':16,'changed':2,'container_widths':5,'metric_rows':6,'frozen':len(frozen)})

if __name__=='__main__':audit()
