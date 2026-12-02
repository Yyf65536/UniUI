"""Combine frozen validation and later development without conflating them."""
from datetime import datetime,timezone
from copy import deepcopy
from pathlib import Path
from viewport_v4.common import ROOT,read,save,sha


def build(output,frozen_report):
    frozen=read(frozen_report)
    paths=dict(frozen_validation=frozen_report,
        accounting=ROOT/'outputs/html20-unique-accounting-20261110.json',
        representation_gap=ROOT/'outputs/html20-v13-review-20261110/REPRESENTATION_DIAGNOSIS.json',
        font_classifier_probe=ROOT/'outputs/html-v14-font-probe-20261110/FONT_FIT_CLOSURE.json',
        font_replacement_probe=ROOT/'outputs/html-font-catalog-diagnosis-20261110/CLOSURE.json',
        terminal_alias_probe=ROOT/'outputs/html-v16-terminal-alias-probe-20261110/RESULT.json',
        representation_capacity=ROOT/'outputs/html20-representation-capacity-20261110/RESULT.json',
        glm_length_diagnosis=ROOT/'outputs/html20-v17-review-20261110/LENGTH_DIAGNOSIS.json')
    baseline=ROOT/'outputs/html20-v11-review-20261110/complete_SUMMARY.json'
    prior=read(baseline)
    pilot_run=ROOT/'outputs/html20-v17-fonts-20261110'
    pilot_review=ROOT/'outputs/html20-v17-review-20261110'
    pilot_files=dict(summary=pilot_review/'pilot_SUMMARY.json',audit=pilot_review/'pilot_AUDIT.json',
        proof=pilot_review/'PILOT_PROVENANCE.json',selection=pilot_run/'PILOT_SELECTION.json',closure=pilot_run/'PILOT_CLOSURE.json',
        plan=pilot_run/'DEVELOPMENT_PLAN.json',manual_visual=pilot_review/'PILOT_MANUAL_VISUAL_REVIEW.json',
        viewer=ROOT/'outputs/html20-v17-pilot-acceptance-20261110/index.html',
        viewer_qa=ROOT/'outputs/html20-v17-pilot-acceptance-20261110/QA.json',
        compatibility=ROOT/'outputs/html-v17-font-compatibility-20261110/RESULT.json')
    pd={k:read(p) for k,p in pilot_files.items() if p.suffix=='.json'}
    assert len(pd['summary']['rows'])==45 and len(pd['summary']['pending'])==255
    assert not pd['audit']['inflight'] and pd['proof']['status']=='passed'
    assert pd['viewer_qa']['status']=='passed' and pd['manual_visual']['status']=='reviewed'
    pilot_results={m:deepcopy(v['all20']) for m,v in pd['summary']['models'].items()}
    for result in pilot_results.values():
        for coverage in result['coverage'].values():
            coverage['planned']=3;coverage['completed_render_fraction']=coverage['statuses'].get('rendered',0)/3
    font_pilot=dict(scope='Three predeclared existing development pages only; not additional independent samples.',
        pages=pd['plan']['pilot_pages'],results=pilot_results,selection=pd['selection'],closure=pd['closure'],
        selection_note='The frozen V17 gate uses an internal missing-comparison rejection sentinel for GLM. That relative_ssim_change is not a measured effect; with n0 the metric is unavailable. The displayed result tables retain n0 and missing scores.',
        artifacts={k:dict(path=str(p),sha256=sha(p)) for k,p in pilot_files.items()})
    paths.update({'v17_pilot_'+k:p for k,p in pilot_files.items()})
    frame_run=ROOT/'outputs/html20-v18-content-frame-20261110'
    frame_review=ROOT/'outputs/html20-v18-review-20261110'
    frame_files=dict(plan=frame_run/'DEVELOPMENT_PLAN.json',wire=frame_run/'WIRE_PREFLIGHT.json',
        compatibility=ROOT/'outputs/html-v18-content-frame-compatibility-20261110/RESULT.json')
    if (frame_run/'PREFLIGHT_CLOSURE.json').exists():
        frame_files['closure']=frame_run/'PREFLIGHT_CLOSURE.json'
        frame_pilot=dict(scope='One actual GLM1963g04 generation cell; full three-page pilot not started.',
            status='stopped_wire_preflight',closure=read(frame_files['closure']))
    else:
        frame_files.update(summary=frame_review/'pilot_SUMMARY.json',audit=frame_review/'pilot_AUDIT.json',
            proof=frame_review/'PILOT_PROVENANCE.json',transport=frame_review/'PILOT_TRANSPORT_AUDIT.json',
            selection=frame_run/'PILOT_SELECTION.json',closure=frame_run/'PILOT_CLOSURE.json',
            manual_visual=frame_review/'PILOT_MANUAL_VISUAL_REVIEW.json',
            viewer=ROOT/'outputs/html20-v18-pilot-acceptance-20261110/index.html',
            viewer_qa=ROOT/'outputs/html20-v18-pilot-acceptance-20261110/QA.json')
        fd={k:read(p) for k,p in frame_files.items() if p.suffix=='.json'}
        assert len(fd['summary']['rows'])==45 and len(fd['summary']['pending'])==255
        assert not fd['audit']['inflight'] and fd['proof']['status']==fd['transport']['status']=='passed'
        assert fd['viewer_qa']['status']=='passed' and fd['manual_visual']['status']=='reviewed'
        frame_results={m:deepcopy(v['all20']) for m,v in fd['summary']['models'].items()}
        for result in frame_results.values():
            for coverage in result['coverage'].values():
                coverage['planned']=3;coverage['completed_render_fraction']=coverage['statuses'].get('rendered',0)/3
        frame_pilot=dict(scope='Same three existing development pages. Joint explicit-content-frame and symmetric GLM32K budget development test; not an isolated frame or font causal ablation.',
            status='complete_development3',pages=fd['plan']['pilot_pages'],results=frame_results,
            selection=fd['selection'],closure=fd['closure'])
    frame_pilot['artifacts']={k:dict(path=str(p),sha256=sha(p)) for k,p in frame_files.items()}
    paths.update({'v18_pilot_'+k:p for k,p in frame_files.items()})
    candidates=[]
    versions=[('v13','intrinsic'),('v14','ink'),('v15','recursive')]
    if pd['selection']['expand_same20']:versions.append(('v17','fonts'))
    if frame_pilot.get('selection',{}).get('expand_same20'):versions.append(('v18','content-frame'))
    for version,name in versions:
        run=ROOT/f'outputs/html20-{version}-{name}-20261110'
        review=ROOT/f'outputs/html20-{version}-review-20261110'
        viewer=ROOT/f'outputs/html20-{version}-acceptance-20261110'
        files=dict(summary=review/'complete_SUMMARY.json',audit=review/'complete_AUDIT.json',
            proof=review/'REGRESSION_AUDIT.json',generation_changes=review/'GENERATION_CHANGE_AUDIT.json',selection=run/'SELECTION.json',closure=run/'CLOSURE.json',
            viewer=viewer/'index.html',viewer_qa=viewer/'QA.json',plan=run/'DEVELOPMENT_PLAN.json',
            native=ROOT/f'outputs/html20-{version}-native-typography-20261110/SUMMARY.json',
            overlaps=ROOT/f'outputs/html20-{version}-overlap-review-20261110/SUMMARY.json')
        if version == 'v15':
            files.update(transport=review/'TRANSPORT_AUDIT.json',manual_visual=review/'MANUAL_VISUAL_REVIEW.json')
        if version in ('v17','v18'):files.update(manual_visual=review/'MANUAL_VISUAL_REVIEW.json')
        if version=='v18':files.update(transport=review/'TRANSPORT_AUDIT.json')
        d={k:read(f) for k,f in files.items() if f.suffix=='.json'}
        summary=d['summary'];audit=d['audit'];proof=d['proof']
        assert len(summary['rows'])==300 and not summary['pending'] and not audit['inflight']
        assert proof['status']=='passed' and d['viewer_qa']['status']=='passed'
        if version == 'v15':
            assert d['transport']['status']=='passed'
            assert d['transport']['accepted_states_verified']+len(d['transport']['failed_states'])==576
            assert d['manual_visual']['status']=='reviewed'
        if version in ('v17','v18'):assert d['manual_visual']['status']=='reviewed'
        if version=='v18':assert d['transport']['status']=='passed'
        usage=[]
        for model in summary['models']:
            for arm in ('dsl','html'):
                fields={r['field']:r['value'] for r in audit['usage'] if r['model']==model and r['arm']==arm}
                usage.append(dict(model=model,arm=arm,
                    physical_calls=sum(r['model']==model and r['arm']==arm for r in audit['requests']),
                    input_tokens=fields.get('input_tokens',fields.get('prompt_tokens',0)),
                    output_tokens=fields.get('output_tokens',fields.get('completion_tokens',0)),total_tokens=fields.get('total_tokens',0)))
        candidates.append(dict(version=version,run=str(run),scope='all20 development/regression, not held-out',
            selected_by_declared_gate=d['selection']['adopted'],selection=d['selection'],
            results=summary['models'],rendered_cells=d['closure']['rendered_cells'],
            first_attempt_and_final_group_success=proof['group_statistics'],
            model_stage_change_counts=d['generation_changes']['summary'],
            physical_calls=audit['physical_calls_in_run'],new_calls=audit['new_physical_calls'],
            inherited_calls=audit['inherited_physical_calls'],usage=usage,
            wrap_guard_rejections=d['closure']['wrap_guard_rejections'],
            native_typechecked=d['native']['checked'],native_typecheck_passed=d['native']['passed'],
            native_rendered=False,unavailable_metrics=proof['unavailable_metrics'],
            artifacts={k:dict(path=str(p),sha256=sha(p)) for k,p in files.items()}))
        paths.update({version+'_'+k:p for k,p in files.items()})
    eligible=[c for c in candidates if c['selected_by_declared_gate']]
    # A single all-model version is selected; never combine per-model/page wins.
    chosen=max(eligible,key=lambda c:c['results']['gpt-5.6-luna']['all20']['full_vs_direct']['ssim_gray_fullframe_v1']['delta']) if eligible else None
    selected_version=chosen['version'] if chosen else 'v11'
    selected=chosen['results'] if chosen else prior['models']
    latest=candidates[-1]
    accounting=read(paths['accounting']);assert not accounting['inflight']
    active=read(output.parent/'HTML20_ACTIVE_20261110.json')
    save(output,dict(completed_utc=datetime.now(timezone.utc).isoformat(),status='complete_overnight20',
        outcome='All scheduled candidates are closed. A successful render is not evidence of superiority. See per-model paired differences and retained negative results.',
        selected_uniform_method=selected_version,
        selection_scope='One uniform version across all models/pages under the declared development gate. V11 frozen extension remains separately reported even when a later development candidate is selected.',
        goal_all_models_mean_ssim_above_direct=all(x['all20']['full_vs_direct']['ssim_gray_fullframe_v1']['delta']>0 for x in selected.values()),
        selected_results={m:x['all20'] for m,x in selected.items()},
        latest_candidate=latest['version'],latest_candidate_results={m:x['all20'] for m,x in latest['results'].items()},
        latest_candidate_scope='Latest completed all20 candidate only; later bounded pilots are reported separately.',
        frozen_validation= dict(path=str(frozen_report),sha256=sha(frozen_report),
            all20={m:x['all20'] for m,x in prior['models'].items()},
            extension10={m:x['extension10'] for m,x in prior['models'].items()}),
        development_candidates=candidates,
        font_registry_pilot=font_pilot,
        content_frame_pilot=frame_pilot,
        changes=['Generation evidence and validation preserve operational hierarchical DSL and Mobile shallow/local synthesis.',
            'Precise source borders, filled-surface boundaries and current text advance are fed back to the model. Source/DOM diagnostics and budgets apply equally to Direct.',
            'A shared source-proven background-plane compositor change and a symmetric new-wrap acceptance guard are separately documented; their gains are not labeled pure generation gains.',
            'V14 supplies actual glyph ink width/height, avoiding padded OCR-box font sizing. It does not identify unavailable fonts or rewrite model typography.',
            'V15 tests recursive first-stage DSL synthesis, with a verified lossless tree projection and unchanged canonical Mobile IR; the entire v14 Direct control is reused without rerolls.',
            'V17 tests generation-time Arial/Georgia/Verdana selection in the prior flat DSL, with source-only widths supplied equally to freshly generated Direct and DSL arms. The three-page gate and any conditional20-page extension remain development evidence.',
            'V18 makes content-root direction/dimensions/margins explicit under the fixed shallow ownership frame, then lowers to the unchanged canonical validator/compiler. Old valid content is preserved in the offline probe. GLM receives32K on both arms after observed16K truncation; Luna/DeepSeek retain the full unchanged V17 Direct control. Historical failures are never relabeled.',
            'The source font classifier prototype was rejected before API use because it misclassified glyph styles.',
            'An offline terminal-alias probe could remove exact duplicate host dimensions, but correctly rejected a conflicting container direction. It did not restore both failed groups and was not adopted; no V16 full20 experiment was run.'],
        mobile_alignment=dict(frozen['mobile_alignment'],late_development_differences=[
            'V15 recursive wire and V18 explicit content-frame wire both lower to the existing canonical Mobile hierarchy; they are generation-interface changes, not post-hoc DSL export from HTML.',
            'V17/V18 add named font options and explicit native font mapping with Android fallbacks. Native visual parity has not been tested.',
            'V18 GLM uses32K on both arms; the prior GLM/Mobile setting was16K. No Mobile paid rerun or paused bulk run was started. Report this budget difference explicitly.']),
        next_representation_change=read(paths['representation_gap']),
        remaining_representation_constraints=read(paths['representation_capacity']),
        glm_length_failure_analysis=read(paths['glm_length_diagnosis']),
        budget=dict(unique_physical_calls=accounting['unique_physical_calls'],inflight=[],
            scope='Deduplicated physical requests across V5/shared-shallow/V7/V9/V10/V11/V12/V13/V14/V15/V17/V18. Previous-day requests excluded. Exact inherited request receipts are counted once, not independent samples.',
            local_group_cap=2,v12_development_exception_cap=3,output_caps={'gpt-5.6-luna':16384,'glm-5.3-flash':16384,'deepseek-v4.1-flash':32768},
            v18_output_cap_change={'glm-5.3-flash':32768},
            actual_billed_cost_usd=None,equal_actual_token_use=False,
            explanation='Both arms share physical-call and output-token ceilings; realized request/token consumption can differ. Failed attempts are included. No bill amount was obtained.'),
        quota=active.get('quota_reset_audit',{}),
        limits=['V13/V14/V15 tune on outputs from the expanded20; they are development/regression, not fresh generalization validation.',
            'V17 uses an existing three-page development subset and expands to the same20 only if its declared gate passes. Named RN fonts map to generic Android fallbacks; no native glyph-parity claim.',
            'V18 uses the same three-page subset and conditionally expands only on its predeclared gate. Its GLM32K change affects both arms; cross-version results are not an isolated equal-budget causal frame comparison.',
            'One realization per page/model and substantial cached reuse. Bootstrap describes paired page variation, not model sampling variance.',
            'The strong Direct control shares perception, shallow plan, source evidence, grouping, composition and model visual feedback. Full DSL additionally executes fixed DSL feedback; this comparison does not isolate a causal DSL effect.',
            'All14 metrics remain in each viewer/report. No post-score image alignment, cropping, masking or per-page best-output selection.',
            'Native exports are typechecked only; native visual parity and responsive/runtime behavior remain untested.'],
        artifacts={k:dict(path=str(p),sha256=sha(p)) for k,p in paths.items()},
        report_builder=dict(path=str(Path(__file__).resolve()),sha256=sha(__file__))))
    print(output)


if __name__=='__main__':
    import sys
    build(*(Path(p).resolve() for p in sys.argv[1:]))
