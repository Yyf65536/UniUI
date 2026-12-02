"""Read-only result audit and versioned handoff; never touches baseline scores."""
import collections,hashlib
from .common import *
from .gates import gate
from .readiness import evaluate
from .strict_wire import audit_icon_metrics
from viewport_v3_live.geometry_gate_v2 import gate as old_gate

def main():
 live=OUT/'openai-1';probe=OUT/'icon-contract-probe-1';rows=[]
 assert read(live/'PROGRESS.json')['status']=='completed' and read(probe/'PROGRESS.json')['status']=='completed'
 for r in read(OUT/'spacing-replay-1/SUMMARY.json')['rows']:
  rows.append({'page':r['page'],'evidence':'saved OpenAI output; offline spacing only','folder':r['folder']})
 for p in ['159','129','2','177']:
  r=read(live/f'page-{p}/RESULT.json');rows.append({'page':p,'evidence':'new official OpenAI generation','folder':r['final_folder']})
 for r in rows:
  f=Path(r['folder']);u=read(f/'unified-dsl.json');rendered=read(f/'render/GeneratedScreen.json')
  assert rendered['renderer']=='react-native-expo-web' and rendered['typechecked'] is True and not rendered['pageErrors']
  assert [rendered['width'],rendered['height']]==u['canvas']
  result=gate(u,rendered) if 'topology'in u else old_gate(u,rendered)
  assert result['geometry_check_passed']
  r.update(geometry_passed=True,geometry_issues=len(result['issues']),typechecked=True,node_count=read(f/'COMPILE_PROOF.json')['node_count'],
           icon_metric_issues=audit_icon_metrics(read(f/'local.json')),code_sha256=sha(f/'GeneratedScreen.tsx'))
  if r['page'] in ['159','129','2','177']:
   initial=live/f'page-{r["page"]}/initial';r['initial_geometry_passed']=read(initial/'STRONG_GATE.json')['geometry_check_passed']
   r['local_correction_batches']=[p.parent.name for p in (live/f'page-{r["page"]}').glob('local-*/GEOMETRY_CORRECTION.json') if read(p)['accepted']]
 events=[__import__('json').loads(l) for l in (probe/'requests.jsonl').read_text().splitlines()]
 prefix=(live/'requests.jsonl').read_bytes();assert (probe/'requests.jsonl').read_bytes().startswith(prefix)
 started={e['request_id']:e for e in events if e['event']=='started'}
 closed={e['request_id']:e for e in events if e['event'] in ('completed','failed')}
 assert len(started)==26 and len(closed)==26 and set(started)==set(closed)
 assert len(events)==52 and all(e['event']=='completed' for e in closed.values())
 assert all(e['model']==e['response_model']=='gpt-5.6-terra' for e in closed.values())
 usage=collections.Counter()
 for e in closed.values():
  raw=read(e['response_file']);assert raw['status']=='completed' and raw['model']=='gpt-5.6-terra'
  req=read(e['request_file']);assert req['endpoint']=='https://api.openai.com/v1/responses' and req['sdk_retries']==0
  for k in ['input_tokens','output_tokens','total_tokens']:usage[k]+=raw['usage'][k]
  usage['reasoning_tokens']+=raw['usage']['output_tokens_details']['reasoning_tokens']
 freeze=read(OLD/'UPSTREAM_FREEZE.json')['bindings']
 for p,d in freeze.items():assert sha(p)==d,p
 sources=read(OUT/'SOURCES.json')
 for entry in sources.values():
  for key in ['source','native_content','reference']:assert sha(entry['receipt'][key])==entry['receipt'][key+'_sha256']
 reviews={
  '373':{'complete':None,'status':'existing semantic inventory preserved; complete source-content acceptance not asserted'},
  '21':{'complete':None,'status':'existing semantic inventory preserved; complete source-content acceptance not asserted'},
  '159':{'complete':False,'status':'unsupported source artwork and icon substitutions remain; geometry success is not full reconstruction',
         'ocr_review':['Q奶茶 contains search glyph misrecognized as Q','神游商家 is source 神券商家','连锁/捞派新年/快乐连连 are present in output, OCR/order mismatch'],
         'source_image':sources['159']['receipt']['reference']},
  '129':{'complete':False,'status':'source share control and favorite/comment/like icons omitted; nine-icon catalogue cannot represent them faithfully',
         'ocr_review':'莫动画结合扁 is partially occluded body text assigned to toolbar by maximum-area OCR ownership; cannot certify underlying unseen text',
         'source_image':sources['129']['receipt']['reference']},
  '2':{'complete':None,'status':'source logos/artwork and OCR YAD mismatch require representation/content verification; not accepted by geometry alone'},
  '177':{'complete':None,'status':'nonoccluding folder/greeting geometry passed; full source control/icon completeness remains unverified'}}
 readiness=evaluate(rows,reviews);save(OUT/'RELEASE_GATE.json',readiness)
 preservation=verify()
 audit={'created_utc':now(),'rows':rows,'fixed_geometry_denominator':6,'geometry_passed':6,
        'new_openai_page_denominator':4,'new_openai_geometry_passed':4,'offline_saved_page_denominator':2,'offline_saved_geometry_passed':2,
        'original20_preflight_valid':20,'original20_preflight_denominator':20,
        'source_reviews':'159 core correction;129 explicit occluding overlay;177 explicit nonoccluding layer;2 generic recursive sidebar',
        'new_source_reviewed_geometry_not_automatic_generalization':True,
        'request_ledger':{'started':26,'completed':26,'failed':0,'open':0,'cap':48,'response_models':['gpt-5.6-terra'],
          'known_usage':dict(usage),'amount_usd':None,'exact25_request_prefix_preserved':True,
          'previous_development_round_started':29,'combined_development_started':55,'combined_development_completed':52,'combined_development_failed':3,
          'three_historical_transport_outcomes_usage_cost':'unknown; not reclassified'},
        'strict_icon_probe':read(probe/'RESULT.json'),'offline_tests_passed':45,
        'historical_response_decisions_unchanged':103,'old_compiles_byte_identical':11,'upstream_bindings_verified':len(freeze),
        'preservation':preservation,'legacy_allowed':readiness['legacy_allowed'],'legacy_requests':0,
        'new_14_metrics_computed':False,'original_14_metrics_and_protocol_changed':False,
        'limitations':['Geometry is not content completeness or pixel quality','No general high success rate established across models',
                       'This is development on existing images, not held-out independent testing','GUIGroup is borrowed upstream','No DSL causal claim'],
        'implementation_bindings':{str(p):sha(p) for p in Path(__file__).parent.glob('*.py')}}
 save(OUT/'FINAL_AUDIT.json',audit)
 save(OUT/'ACTIVE_HANDOFF.json',{'status':'target_geometry_repaired_content_capability_gaps_remain','pid':None,'active_processes':[],
       'report':str(OUT/'REPORT.md'),'audit':str(OUT/'FINAL_AUDIT.json'),'geometry_passed':6,'geometry_denominator':6,
       'requests_started_completed_failed_open':[26,26,0,0],'legacy_status':'not_run_release_gate_false','old_automation20':'PAUSED','old_uniui50':'PAUSED',
       'next_steps':['Keep strict icon metrics wire; never silently use default20 for a smaller icon box',
          'Implement explicit validated representation capability for missing source controls/assets in a separate version; do not accept unsupported icons by weakening enum',
          'Make occlusion-aware OCR/content ownership and source coverage a gate; do not equate preserved generated inventory with source completeness',
          'Once representation/content and strict geometry gates all pass, execute bounded fixed-cohort GLM/DeepSeek probes with independent credentials and full denominators']})
 lines=['# 分组与边界稳定性修复 v4','',
 '本轮六张问题页的编译、类型检查及节点/实际字形边界检查均通过（6/6）。其中373、21是保存的OpenAI输出离线修复；159、129、2、177是本轮新的OpenAI生成（4/4几何通过）。这不是六次独立新生成成功率，也不是内容完整率或视觉得分。','',
 '| 页面 | 定位与修复 | 验证 |','|---|---|---|',
 '|373|导航容器水平间距挤出换行；仅减少根容器gap和左右padding|原有文字、字号、结构、动作不变，零越界；0 API|',
 '|21|卡片垂直padding和gap导致底部按钮溢出；仅调整根容器纵向间距|原有文字、字号、结构、动作不变，零越界；0 API|',
 '|159|上游筛选框误含前一行；依据源图与OCR把native top533改到空白间隙560|保留所有10组；新OpenAI生成及1批布局纠错后零越界|',
 '|129|真实浮动工具条与文章重叠，不能塞进平面行带|显式有遮挡浮层，正文与工具条都保留；1批纠错后零越界|',
 '|2|字母侧栏跨越多行|递归行列分区，保留17组；1批纠错后零越界|',
 '|177|文件夹与问候栏的包围框相交，但源图文字横向分离|显式无文字遮挡层，增加实际字形相交检查；1批纠错后零越界|','',
 '新分组预检20/20；其中3页有明确的源图审阅注释，不能宣称全自动泛化。原来通过的16页沿用原预检；4个拓扑合成样例也通过真实RN类型检查与渲染。','',
 '## schema与错误定位','',
 '发现图标容器width/height不会设置MaterialIcons字形大小：缺少fontSize时编译器默认20px，8px盒子仍会显示20px图标。新增收紧的strict_wire要求图标显式fontSize、lineHeight、color，旧图标枚举与节点约束保持不变。一次官方API导航组探针通过：仅增加缺失字号/行高，其余已有样式、文字、层级、动作精确保持，整页重新渲染仍零越界。该新schema尚未在完整六页或其他模型上重新验证。','',
 '错误证据保留到JSON指针、group/node、预期区域和实测字形边界。45项离线测试通过；103份历史输出的验证判定一致，11份原编译源码和证明逐字节一致。','',
 '## 尚未解决；不启动跨模型付费验证','',
 '几何合格不等于完整重建。源图对照确认129漏掉分享控件及收藏/评论/点赞图标；当前只有9种允许图标，无法忠实表达这些控件。159仍有不可表达的图片/图标替代，2/177的完整内容尚未验收。模型首稿的遗漏不会因为后续“语义清单保持不变”就自动变成合格。','',
 '未扩宽图标枚举、未新增非法样式、未删除节点换通过、未增加裁剪遮挡或降低字号掩盖溢出。需要在独立版本补齐实际可编译、可验证的控件/素材表达和遮挡感知的内容归属，再用固定样本验证。RELEASE_GATE已明确阻止把纯几何通过升级为整体稳定；GLM与DeepSeek本轮均未跑，不能记为失败或成功。','',
 '## 请求与保留','',
 f'本轮26次物理OpenAI请求：26 completed、0 failed、0在途，上限48；其中四页21次初始请求、4次布局纠错及1次图标schema探针。所有响应模型均为gpt-5.6-terra，reasoning low。已知usage：{dict(usage)}；金额未计算。前轮29次请求单独保留，合计开发请求55；其中历史3次连接失败的服务端结果、usage和金额仍unknown。',
 '',f'核对{preservation["files"]}项历史文件及{len(freeze)}项上游冻结绑定未变；原20×3的协议、原成绩和14指标未改，本轮未重新打14指标。旧automation20与uniui50保持PAUSED。','',
 '逐页结果：[FINAL_AUDIT.json](./FINAL_AUDIT.json)；推广门禁：[RELEASE_GATE.json](./RELEASE_GATE.json)；恢复入口：[ACTIVE_HANDOFF.json](./ACTIVE_HANDOFF.json)。','',
 '本轮为历史图库开发诊断，GUIGroup为借用上游；不作为独立测试、模型排名或DSL因果证据。']
 (OUT/'REPORT.md').write_text('\n'.join(lines)+'\n')
 print({'geometry':(6,6),'ledger':audit['request_ledger'],'legacy_allowed':readiness['legacy_allowed'],'preservation':preservation})
if __name__=='__main__':main()
