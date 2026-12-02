"""Build a complete acceptance record from audited results, never inferred wins."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from viewport_v4.common import ROOT, read, save, sha


MAIN_METRICS = ('ssim_gray_fullframe_v1', 'lpips_alex_v01', 'text_box_iou_coverage',
                'matched_center_distance_diagonal', 'character_multiset_f1', 'ms_ssim_rgb')


def build(output):
    run = ROOT/'outputs/html20-v11-matched-20261110'
    review = ROOT/'outputs/html20-v11-review-20261110'
    paths = dict(summary=review/'complete_SUMMARY.json', audit=review/'complete_AUDIT.json',
        freeze_audit=review/'FREEZE_AUDIT.json', cohort=ROOT/'outputs/html20-v6-inputs-20261110/COHORT.json',
        method_freeze=run/'METHOD_FREEZE.json', protocol=run/'PROTOCOL.json', closure=run/'CLOSURE.json',
        native=ROOT/'outputs/html20-v11-native-typography-20261110/SUMMARY.json',
        native_original_development=ROOT/'outputs/html20-v11-native-20261110/SUMMARY.json',
        native_typography_compatibility=ROOT/'outputs/html-native-typography-smoke-20261110/COMPATIBILITY.json',
        visual_development=review/'VISUAL_REVIEW_DEVELOPMENT.json',
        overlaps=ROOT/'outputs/html20-v11-overlap-review-20261110/SUMMARY.json',
        accounting=ROOT/'outputs/html20-unique-accounting-20261110.json',
        viewer=ROOT/'outputs/html20-v11-acceptance-20261110/index.html',
        viewer_qa=ROOT/'outputs/html20-v11-acceptance-20261110/QA.json',
        v12=ROOT/'outputs/html20-v12-reserved-visual-20261110/CLOSURE.json')
    data = {k:read(v) for k,v in paths.items() if v.suffix == '.json'}
    summary, audit, freeze = data['summary'], data['audit'], data['freeze_audit']
    assert not summary['pending'] and len(summary['rows']) == 300
    assert not audit['inflight'] and freeze['status'] == 'passed'
    expected_native = sum(r['arm']=='full' and r['render_status']=='rendered' for r in summary['rows'])
    assert data['native']['checked'] == expected_native and not data['native']['pending']
    assert not data['accounting']['inflight'] and not data['overlaps']['pending']
    main = []
    stages = {}
    for model, splits in summary['models'].items():
        for split, values in splits.items():
            metrics = values['full_vs_direct']
            main.append(dict(model=model, split=split,
                ours_success=values['coverage']['full'], direct_success=values['coverage']['direct_groups'],
                paired_metrics={k:metrics[k] for k in MAIN_METRICS if k in metrics}))
        stages[model] = {name:{k:v for k,v in values.items() if k in MAIN_METRICS}
            for name,values in splits['all20'].items() if name != 'coverage'}
    history = []
    for version in ('v9','v10','v11','v12'):
        label = 'development' if version in ('v11','v12') else 'complete'
        file = ROOT/f'outputs/html20-{version}-review-20261110/{label}_SUMMARY.json'
        old = read(file)
        history.append(dict(version=version, scope='original10 development only',
            group_call_cap=3 if version == 'v12' else 2, adopted_as_primary=version == 'v11',
            source=str(file), source_sha256=sha(file),
            by_model={m:{k:v for k,v in row['development10']['full_vs_direct'].items() if k in MAIN_METRICS}
                for m,row in old['models'].items()}))
    usage = []
    for model in data['protocol']['models']:
        for arm in ('dsl','html'):
            rows = [r for r in audit['usage'] if r['model']==model and r['arm']==arm]
            fields = {r['field']:r['value'] for r in rows}
            usage.append(dict(model=model, arm=arm,
                physical_calls=sum(r['model']==model and r['arm']==arm for r in audit['requests']),
                input_tokens=fields.get('input_tokens',fields.get('prompt_tokens',0)),
                output_tokens=fields.get('output_tokens',fields.get('completion_tokens',0)),
                total_tokens=fields.get('total_tokens',0)))
    structural = []
    for row in summary['rows']:
        if row['arm']!='full' or row['render_status']!='rendered':
            continue
        file = Path(row['render_folder'])/'unified-dsl.json'
        dsl = read(file)
        kinds = Counter()
        depths = []
        def walk(node, depth):
            kinds[node['kind']] += 1
            depths.append(depth)
            for child in node.get('children',[]):
                walk(child, depth+1)
        for component in dsl['components']:
            walk(component['root'],1)
        structural.append(dict(model=row['model'],page=row['page'],components=len(dsl['components']),
            nodes=sum(kinds.values()),node_kinds=dict(kinds),max_local_depth=max(depths),
            canonical_dsl=str(file),canonical_dsl_sha256=sha(file)))
    active = read(output.parent/'HTML20_ACTIVE_20261110.json')
    save(output, dict(completed_utc=datetime.now(timezone.utc).isoformat(),status='complete',
        primary_method='v11, fixed2-call ceiling per group per arm',
        scope=dict(pages=data['cohort']['pages'],development10=data['cohort']['original10'],
            extension10=data['cohort']['extension10'],models=data['protocol']['models'],
            page_stage_cells=300,groups_per_model_per_arm=96,
            definition='Success means structurally accepted groups and completed rendering, not visual perfection. Source-compatible historical screenshots; old10 used repeatedly for development, new10 local generation after v11 method freeze. Shared shallow plans were prepared earlier. No image substitution.'),
        main_results=main,stage_contributions=stages,development_history=history,
        relative_effect_status={m:dict(
            ssim_mean_above_direct=rows['all20']['full_vs_direct']['ssim_gray_fullframe_v1']['delta']>0,
            ssim_paired_page_interval_above_zero=rows['all20']['full_vs_direct']['ssim_gray_fullframe_v1']['paired_bootstrap_95'][0]>0,
            lpips_mean_below_direct=rows['all20']['full_vs_direct']['lpips_alex_v01']['delta']<0)
            for m,rows in summary['models'].items()},
        generation_changes=[
            '生成前共享源图字体宽度、文字行、区域归属、内容内边距、填色面和边界证据。补充sans-serif以及可执行的斜体、字距字段。',
            '组内生成采用完整层次DSL；明确外框方向与内部内容容器的区别，处理跨列标题、局部侧栏和重复卡片。',
            '结构校验保留严格语义约束，精简重复schema并给出字段级错误；只允许有凭据的空children/nodes传输别名归一化。',
            '生成期视觉纠错增加源图单行换行、闭合边框小数像素偏移、填色边界和背景点诊断。模型修改完整局部描述，宿主诊断不直接改其布局。',
            '共享画布合成修复窄背景条被组内不透明填色遮盖的问题；这是合成修复，不能全部算成生成收益。',
            'v12另试保留独立视觉纠错额度并检测源图分离文字的重叠。18次新增调用，旧10张整体标准未通过，保留完整结果且未扩展。'],
        budget=dict(wire_output_token_caps=data['protocol']['wire_max_tokens'],reasoning='low',
            group_physical_ceiling_per_arm=2,maximum_local_calls=1152,
            primary_ledger_calls=audit['physical_calls_in_run'],primary_new_calls=audit['new_physical_calls'],
            primary_inherited_calls=audit['inherited_physical_calls'],usage=usage,
            development_unique_physical_calls=data['accounting']['unique_physical_calls'],
            development_accounting_scope='V5 inputs/shared-shallow and V5/V7/V9/V10/V11/V12/V13/V14/V15/V17/V18 local ledgers, deduplicated by physical request ID. Previous-day225 calls excluded. Source GUIGroup and old10 shallow plans were cached; these counts are not a new end-to-end upstream cost.',
            billed_cost_usd=None,note='Both arms have identical call/output-token ceilings, not identical realized token consumption. input_tokens/prompt_tokens are aliases and are not summed twice. Failed attempts remain counted; actual charges were not retrieved.'),
        first_attempt_and_final_group_success=freeze['group_statistics'],
        native_export=dict(planned=60,checked=data['native']['checked'],passed=data['native']['passed'],
            failed_typechecks=data['native']['failed_typechecks'],native_rendered=False,
            explanation='Supplemental RN export lowers inherited container typography to descendant text styles without mutating the canonical DSL. Old exporter failed6/30 development typechecks; the corrected exporter is checked on every successfully rendered full DSL output. Typechecks do not validate native visual parity or business behavior.'),
        structural_ir_evidence=structural,
        mobile_alignment=dict(shared=['source/group ownership','shallow/local hierarchical synthesis','validation/composition','backend compilation','fixed feedback'],
            differences=['HTML uses one group per request rather than Mobile batches of up to3 groups.','The expanded generation-time source/DOM visual correction has not been rerun as a formal Mobile experiment.','Logical typography additions and native export adaptation are additive; native-device visual equivalence remains untested.'],
            paper_wording='Report the whole pipeline comparison against shared-perception, shared-shallow, per-group Direct HTML. Direct receives the same source evidence, visual diagnostics, composition and paid ceilings. Full DSL adds deterministic DSL feedback. This is not an isolated causal DSL or prompt effect. Short-table and schema wording are implementation details inside generation/validation.',
            ablation='raw is first structurally accepted output, possibly after structural retry, before model preview correction. generated includes model preview correction. full adds fixed feedback. A no-visual-feedback condition must omit both model preview correction and fixed feedback.'),
        limits=['Bootstrap intervals describe paired page variation in a small development/extension cohort; they do not measure model sampling variance or correct for many development trials.','The cohort excludes incompatible group topology and some canvas/group sizes, and cannot represent all websites.','Custom fonts, subtle text geometry, local overlaps, border details and feedback regressions remain possible despite successful rendering.','All14 metrics and all planned cells, including failures and deliberately unrun development extensions, remain available in linked reports.'],
        quota=active.get('quota_reset_audit',{}),
        artifacts={k:dict(path=str(p),sha256=sha(p)) for k,p in paths.items()},
        report_builder=dict(path=str(Path(__file__).resolve()),sha256=sha(__file__))))
    print(output)


if __name__ == '__main__':
    import sys
    build(Path(sys.argv[1]).resolve())
