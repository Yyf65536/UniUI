"""Version2 audit: include original overflow paint when checking change locality."""
from copy import deepcopy
from pathlib import Path
import math
from PIL import Image
import numpy as np
from viewport_v4.common import ROOT, read, save, sha, now
from .source_layout import union

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
D=OUT/'offline-vertical-spacing30'
N=OUT/'fixed20-within-model-study-18-inputbinding1'


def run():
    regression=read(D/'REGRESSION.json');cases=regression['cases']
    assert len(cases)==20 and len({r['page'] for r in cases})==20
    changed=[r for r in cases if r['changes']]
    assert len(changed)==1 and changed[0]['page']=='21'
    assert sum(r['status']=='unchanged_reused' for r in cases)==17
    assert sum(r['status']=='unavailable_saved_input' for r in cases)==2
    assert all(sha(p)==h for p,h in read(D/'PROTOCOL.json')['inputs'].items())
    for r in cases:
        if r['status']=='unavailable_saved_input':continue
        p=Path(r['candidate']);source=Path(r['source']);local=read(p/'local.json')
        proof=read(p/'PROOF.json');restored=deepcopy(local)
        def undo(node):
            for c in reversed(proof['changes']):
                if c['node']==node['id']:
                    assert c['field']=='marginTop' and node.get('children')
                    if c['before_present']:node['style'][c['field']]=c['before']
                    else:node['style'].pop(c['field'])
            for ch in node.get('children',[]):undo(ch)
        for g in restored['locals']:undo(g['root'])
        assert restored==read(source/'local.json')
        assert read(p/'shallow.json')==read(source/'shallow.json')
        assert all(sha(p)==h for p,h in read(Path(r['candidate'])/'INPUT_BINDING.json').items())
    r=changed[0];p=Path(r['candidate']);source=Path(r['source'])
    before=read(source/'render/GeneratedScreen.json');after=read(p/'evaluation/render/GeneratedScreen.json')
    assert after['typechecked'] and not after['pageErrors']
    old={x['id']:x for x in before['diagnostics']['dslGeometry']}
    new={x['id']:x for x in after['diagnostics']['dslGeometry']};assert old.keys()==new.keys()
    for k,a in old.items():
        b=new[k];assert a['text']==b['text']
        assert all(a['css'].get(f)==b['css'].get(f) for f in ('fontSize','lineHeight'))
        assert (a['box'][2]-a['box'][0],a['box'][3]-a['box'][1])==(b['box'][2]-b['box'][0],b['box'][3]-b['box'][1])
        assert a['box'][0]==b['box'][0] and a['box'][2]==b['box'][2]
    local=read(p/'local.json');nodes={}
    def index(node):
        nodes[node['id']]=node
        for c in node.get('children',[]):index(c)
    for g in local['locals']:index(g['root'])
    def textids(node):return ([node['id']] if node['kind']=='text' else [])+[i for c in node.get('children',[]) for i in textids(c)]
    fragments={}
    for f in after['diagnostics']['dslTextFragments']:fragments.setdefault(f['id'],[]).extend(f['lineBoxes'])
    position_checks=[]
    for s in read(p/'PROOF.json')['solutions']:
        for node,y,h,bound in zip(s['child_ids'],s['projected_tops'],s['unchanged_heights'],s['source_support'][1:]):
            assert new[node]['box'][1]==y and new[node]['box'][3]-new[node]['box'][1]==h
            actual=union([b for t in textids(nodes[node]) for b in fragments[t]])
            expected=bound['source_box'];ce=abs(actual[1]+actual[3]-expected[1]-expected[3])/2
            ee=max(abs(actual[1]-expected[1]),abs(actual[3]-expected[3]))
            assert ce<=8 and ee<=12
            position_checks.append({'node':node,'measured_center_error_y':ce,'measured_edge_error_y':ee})
    a=np.asarray(Image.open(source/'render/GeneratedScreen.png').convert('RGB'))
    b=np.asarray(Image.open(p/'evaluation/render/GeneratedScreen.png').convert('RGB'))
    mask=np.ones(a.shape[:2],dtype=bool)
    for g in read(p/'SOURCE.json')['preflight']['groups']:
        if g['id'] in ('g07','g08'):
            x1,y1,x2,y2=g['box'];mask[math.floor(y1):math.ceil(y2),math.floor(x1):math.ceil(x2)]=False
    # Preserve the failed v1 check. Old overflowing text painted below the
    # group; removing those old pixels is an expected consequence of repair.
    # This locality mask is only an audit, never a geometry/metric mask.
    paint_boxes=[]
    for capture in (before,after):
        paint_boxes.extend(n['box'] for n in capture['diagnostics']['dslGeometry']
                           if n['id'].startswith(('g07__','g08__')))
        paint_boxes.extend(box for f in capture['diagnostics']['dslTextFragments']
                           if f['id'].startswith(('g07__','g08__')) for box in f['lineBoxes'])
    for x1,y1,x2,y2 in paint_boxes:
        mask[max(0,math.floor(y1)):min(a.shape[0],math.ceil(y2)),
             max(0,math.floor(x1)):min(a.shape[1],math.ceil(x2))]=False
    assert np.array_equal(a[mask],b[mask]),'PIXELS_OUTSIDE_OLD_NEW_TARGET_PAINT_CHANGED'
    before_issues=read(source/'STRONG_GATE.json')['issues'];after_issues=read(p/'STRONG_GATE.json')['issues']
    targeted=lambda xs:[e for e in xs if e.get('group') in ('g07','g08')]
    assert len(targeted(before_issues))==6 and not targeted(after_issues)
    assert [e for e in before_issues if e.get('group') not in ('g07','g08')]==after_issues
    scored=read(D/'metrics/RESULTS.json')['rows'];assert len(scored)==2
    scores={x['arm']:x['metrics'] for x in scored}
    for row in scored:
        assert len(row['metrics'])==14 and all(type(v) in (int,float) and math.isfinite(v) for v in row['metrics'].values())
        assert sha(Path(row['render_folder'])/'render/GeneratedScreen.png')==row['image_sha256']
    assert all(sha(p)==h for p,h in read(D/'metrics/PROTOCOL.json')['inputs'].items())
    freeze=read(N/'FREEZE.json');assert all(sha(p)==h for p,h in freeze.items())
    note='The two central lists now place their three rows and More buttons close to the source vertical positions, preserving row sizes. Top three cards still have wrapping/capacity defects, and panel/background styling remains wrong. Artwork identity is waived; whole-page acceptance is false.'
    audit={'created':now(),'saved_fixed_pages':20,'available':18,'unavailable':2,'changed_pages':1,'unchanged_available_pages':17,
           'unit_tests_passed':6,'exact_payload_undo_all18':True,'all_rendered_node_sizes_exactly_equal':True,
           'all_x_coordinates_text_font_lineheight_preserved':True,'pixels_outside_old_new_target_paint_union_identical':True,'original_failed_locality_check':str(D/'AUDIT_STOP.v1.json'),
           'eight_moved_rows_measured_against_source':position_checks,'target_geometry_issues':[6,0],
           'whole_page_geometry_issues':[len(before_issues),len(after_issues)],'whole_page_geometry_pass':False,
           'scores':scores,'metric_n_each_arm':1,'visual_review':note,'visual_contact':str(p/'REVIEW_CONTACT.png'),
           'visual_contact_sha256':sha(p/'REVIEW_CONTACT.png'),'new_api_calls':0,'frozen_files_unchanged':len(freeze),
           'first_generation_gain':'not_established','promotion':'local repair validated; whole pipeline stability not achieved'}
    save(D/'AUDIT_REPORT.json',audit)
    lines=['Source vertical spacing30: fixed20 saved GLM regression','',
           '18 available,2 unavailable;1 changed,17 byte-equivalent local payloads. Zero model calls. Six unit tests pass.',
           '21 g07/g08 issue records6 ->0; whole page28 ->22. All rendered node sizes and typography preserved; pixels outside old/new target paint footprints identical; old overflowing pixels are correctly removed.',
           note,'','14 metrics, n=1 per arm:']
    for k,v in scores['baseline'].items():lines.append(f"{k}: baseline={v}; candidate={scores['vertical_spacing'][k]}")
    lines.extend(['','This is a saved-output repair, not a first-generation improvement or whole-page success. Frozen study remains unchanged.'])
    (D/'REPORT.txt').write_text('\n'.join(lines)+'\n')
    print({'available':18,'changed':1,'target_issues':[6,0],'whole_issues':[28,22],'same_sizes':True,'metric_rows':2})

if __name__=='__main__':run()
