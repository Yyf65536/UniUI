"""Independent fixed20 saved-output audit; no new generations or selection."""
from copy import deepcopy
import math
import statistics
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha, now
from .feedback_v5 import protected

OUT=ROOT/'outputs/viewport-v8-repair-ablation-20261105'
D=OUT/'offline-feedback33-deepseek'
N=OUT/'fixed20-within-model-study-18-inputbinding1'

def run():
    protocol=read(D/'PROTOCOL.json'); result=read(D/'RESULTS.json'); rows=result['rows']
    freeze=read(N/'FREEZE.json')
    assert all(sha(p)==h for p,h in freeze.items())
    assert all(sha(p)==h for p,h in protocol['inputs'].items())
    assert len(rows)==20 and [r['page'] for r in rows]==protocol['pages']
    snapshot=read(next(p for p in protocol['inputs'] if '/measured-evidence-snapshots/' in p))
    formal={(r['page'],r['arm']):r for r in snapshot['rows'] if r['model']=='deepseek-v4.1-flash'}
    reviewed=[]; undo_checks=0
    for row in rows:
        if row['status']=='unavailable_in_saved_input':
            assert row['candidate'] is None
            continue
        source=Path(row['baseline']);final=Path(row['candidate'])
        proof=read(D/('page-'+row['page'])/'RESULT.json')
        assert protected(read(final/'local.json'))==protected(read(source/'local.json'))
        previous=source
        for step in proof['steps']:
            assert Path(step['measurement_input'])==previous
            assert sha(previous/'render/GeneratedScreen.json')==step['measurement_sha256']
            after=Path(step['output'])
            if step['changes']:
                restored=deepcopy(read(after/'local.json'))
                nodes={}
                def index(node):
                    assert node['id'] not in nodes
                    nodes[node['id']]=node
                    for child in node.get('children',[]):index(child)
                for group in restored['locals']:index(group['root'])
                for c in reversed(step['changes']):
                    node=nodes[c['node']]
                    assert node['style'][c['field']]==c['after']
                    if c.get('before_present',True):node['style'][c['field']]=c['before']
                    else:node['style'].pop(c['field'])
                assert restored==read(previous/'local.json'), 'UNRECORDED_STAGE_MUTATION'
                capture=read(after/'render/GeneratedScreen.json')
                assert capture['typechecked'] and not capture['pageErrors']
                assert read(after/'shallow.json')==read(source/'shallow.json')
                undo_checks+=1
            else:assert after==previous
            previous=after
        assert previous==final
        if row['status']=='rendered':
            reviewed.append({'page':row['page'], 'visually_inspected':False,
                             'accepted':None, 'note':'Automated evaluation; no manual visual acceptance claimed.'})
    scores=read(D/'metrics/RESULTS.json')['rows']
    assert len(scores)==60 and len({(r['page'],r['arm']) for r in scores})==60
    assert all(sha(p)==h for p,h in read(D/'metrics/PROTOCOL.json')['inputs'].items())
    lookup={(r['page'],r['arm']):r for r in scores}
    names=None
    for r in scores:
        if not r['render_folder']:assert r['metrics'] is None;continue
        assert len(r['metrics'])==14 and all(type(v) in (float,int) and math.isfinite(v) for v in r['metrics'].values())
        assert sha(Path(r['render_folder'])/'render/GeneratedScreen.png')==r['image_sha256']
        names=list(r['metrics'])
        if r['arm'] in ('baseline','historical_full'):
            arm='minus_feedback' if r['arm']=='baseline' else 'full'
            old=formal[r['page'],arm]
            assert old['image_sha256']==r['image_sha256']
            assert all(math.isclose(old['metrics'][k],v,rel_tol=1e-10,abs_tol=1e-10) for k,v in r['metrics'].items())
    available=[r for r in rows if r['candidate'] is not None]
    summary={}
    for arm in ('baseline','historical_full','feedback_v6'):
        selected=[r for r in scores if r['arm']==arm and r['metrics'] is not None]
        common=[(r['baseline_common'] if arm=='baseline' else r['candidate_common'])
                if arm!='historical_full' else formal[r['page'],'full']['common_measurement']['result'] for r in available]
        summary[arm]={'evaluable':len(selected),'denominator':20,'geometry_pass':sum(r['geometry_pass'] for r in common),
                      'anchor_pass':sum(r['anchor_gate_pass'] for r in common),
                      'all_automated_conformance_pass':sum(r['code_admissible'] and r['geometry_pass'] and r['anchor_gate_pass'] for r in common),
                      'metrics':{k:{'n':len(selected),'mean':statistics.fmean(r['metrics'][k] for r in selected)} for k in names}}
    paired=[]
    for other in ('baseline','historical_full'):
        paired.append({'other':other,'metrics':{k:{'n':len(available),'pages':[r['page'] for r in available],
            'candidate_minus_other_mean':statistics.fmean(lookup[r['page'],'feedback_v6']['metrics'][k]-lookup[r['page'],other]['metrics'][k] for r in available)} for k in names}})
    audit={'created':now(),'fixed_pages':20,'available_saved_pages':len(available),'unavailable_pages':[r['page'] for r in rows if r['candidate'] is None],
           'changed_pages':len(reviewed),'unchanged_pages':sum(r['status']=='unchanged_reused' for r in rows),
           'exact_stage_undo_checks':undo_checks,'all60_available_rows_have14metrics':True,
           'frozen_files_unchanged':len(freeze),'new_api_calls':0,'same_model_only':True,
           'summary':summary,'paired':paired,'visual_reviews':reviewed,
           'promotion_status':'NOT_PROMOTED: assess paired quality and geometry; no live generation evidence',
           'no_first_generation_gain_established':True,'formal_protocol_and_results_unchanged':True}
    save(D/'AUDIT_REPORT.json',audit)
    lines=['Feedback33 saved-output regression; DeepSeek only, fixed20.', '',
           'All20 available inputs included. Zero model calls. Fixed six-stage sequence; no score-based selection.',
           'All available outputs scored on14 metrics. Unchanged nodes, contents, leaf styles and formal results verified.',
           'Candidate not promoted; first-generation effect unverified. Manual visual acceptance is not claimed.', '']
    for arm,s in summary.items():
        lines.append(f"{arm}: evaluable={s['evaluable']}/20 geometry={s['geometry_pass']}/20 anchors={s['anchor_pass']}/20 combined={s['all_automated_conformance_pass']}/20")
        for k,v in s['metrics'].items():lines.append(f"  {k}: n={v['n']} mean={v['mean']}")
    (D/'REPORT.txt').write_text('\n'.join(lines)+'\n')
    print({a:{k:v for k,v in s.items() if k!='metrics'} for a,s in summary.items()})

if __name__=='__main__':run()
