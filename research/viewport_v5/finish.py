"""Independent layout-probe accounting; no API calls or score recomputation."""
import json,collections,statistics
from pathlib import Path
from viewport_v4.common import ROOT,OUT as V4,read,save,sha,verify,now
from viewport_v4.gates import gate
from .prepare import N,PAGES
from .alignment import compare
MODELS=['glm-5.3-flash','deepseek-v4.1-flash']
def main():
 sources=read(N/'SOURCES.json');rows=[];unique={};requests={};models=[]
 for m in MODELS:
  phase1=N/m;phases=[('initial',phase1)]
  repair=N/'map-json-repair-2'/m
  if (repair/'PROGRESS.json').exists():phases.append(('map_json',repair))
  for phase,folder in phases:
   progress=read(folder/'PROGRESS.json');assert progress['pid'] is None and progress['status']!='running'
   scope=PAGES if phase=='initial' else ['373','21'];counts=collections.Counter()
   for p in scope:
    r=progress['pages'].get(p,{'page':p,'status':'not_run'});row={'model':m,'phase':phase,'page':p,'status':r['status'],'scores':None}
    if r.get('final_folder'):
     f=Path(r['final_folder']);u=read(f/'unified-dsl.json');rendered=read(f/'render/GeneratedScreen.json');checked=gate(u,rendered)
     assert rendered['typechecked'] is True and rendered['renderer']=='react-native-expo-web'
     assert checked['geometry_check_passed']==(r['status']=='geometry_passed')
     alignment=compare(sources[p],rendered);save(N/'alignment'/f'{m}-{phase}-page-{p}.json',alignment)
     row.update(folder=str(f),typechecked=True,geometry_issues=checked['issues'],anchor_match_n=alignment['matched_labels'],anchor_source_n=alignment['source_ocr_labels'],anchor_mean_offset_px=alignment['mean_center_distance_px'])
    else:row.update(error=r.get('error'),failure_stage='generation' if r['status']=='generation_failed' else None)
    rows.append(row);counts[r['status']]+=1
   models.append({'model':m,'phase':phase,'denominator':len(scope),'counts':dict(counts),'success_definition':'strict layout envelope and glyph bounds; excludes artwork fidelity, does not certify all source alignment'})
   ledger=folder/'requests.jsonl'
   if ledger.exists():
    for line in ledger.read_text().splitlines():
     e=json.loads(line)
     if e['event']=='started':
      if e['request_id'] in requests:assert requests[e['request_id']]==e
      requests[e['request_id']]=e
     else:
      if e['request_id'] in unique:assert unique[e['request_id']]==e
      unique[e['request_id']]=e
  allmodel=[e for e in requests.values() if e['model']==m];assert len(allmodel)<=40
 assert set(unique)==set(requests),'UNRESOLVED_PHYSICAL_REQUEST'
 usage=collections.Counter();alias=collections.defaultdict(set)
 for ident,e in unique.items():
  alias[e['model']].add(e.get('response_model'))
  if e.get('usage'):
   for k in ['input_tokens','output_tokens','total_tokens']:usage[k]+=e['usage'].get(k) or 0
  req=read(requests[ident]['request_file']);assert req['endpoint']=='https://gateway.example.invalid/v1/chat/completions' and req['sdk_retries']==0
 preservation=verify()
 for p,d in read(N/'PRESERVED_V4.json').items():assert sha(p)==d,p
 result={'created_utc':now(),'user_scope':'layout and component positions first; artwork fidelity excluded','rows':rows,'phase_summaries':models,
   'ledger':{'started':len(requests),'completed':sum(e['event']=='completed' for e in unique.values()),'failed':sum(e['event']=='failed' for e in unique.values()),'open':0,
      'per_requested_model':dict(collections.Counter(e['model'] for e in requests.values())),'response_models':{m:sorted(v,key=str) for m,v in alias.items()},'known_usage':dict(usage),'amount_usd':None},
   'preservation':preservation,'v4_artifacts_unchanged':True,'new_openai_calls':0,'old_scores_changed':False,'new_14_metrics_computed':False,
   'local_errors_preserved':['preparation-error-1: source rounding/core ownership mismatch; repaired before model calls',
      'map-json-repair-1: local replay mistakenly used old-wire stage responses; zero new requests; raw attempt preserved, separate map-json-repair-2 namespaced requests'],
   'limitations':['Different wire versions reported separately, never best-of aggregation','Existing development sources, not held-out evaluation',
      'Source-alignment diagnostics use only exact text anchors; no invented composite score','DeepSeek response alias does not independently prove requested version identity','GUIGroup is borrowed upstream']}
 save(N/'FINAL_AUDIT.json',result)
 lines=['# 排版优先跨模型验证','',
 '用户2026-11-05明确：图标、图片等美术资源的精确还原不作为验收重点，优先整体排版及组件位置。原协议和原成绩保留；本轮独立记录口径变化。功能组件、文字、源图占位和边界仍须保留。129页补回右上角分享按钮，采用普通占位图标；不是补画原美术资源。','',
 '|请求模型|版本|严格边界通过|生成失败|几何失败|未跑|','|---|---|---:|---:|---:|---:|']
 for r in models:
  c=r['counts'];lines.append(f'|{r["model"]}|{r["phase"]}|{c.get("geometry_passed",0)}/{r["denominator"]}|{c.get("generation_failed",0)}|{c.get("geometry_failed",0)}|{c.get("not_run",0)}|')
 lines+=['','initial使用原稀疏样式wire（图标为特殊对象）；map_json仅对预定373、21页的结构失败进行版本化修复，改为统一且严格的样式对象，并开启JSON语法模式。旧失败不覆盖，不把不同版本混成总体成功率。每模型所有版本累计最多40物理请求。','',
 'OpenAI参考为先前保存/修复的六页，布局包围框通过6/6，本轮OpenAI新增调用0；不是本轮六次新生成。其精确匹配文字锚点的平均中心偏移分别约为373:9.96px、21:9.79px、159:13.58px、129:7.14px、2:8.67px、177:13.56px。未匹配项和OCR误识别单独记录，因此不能把无越界称为精确复原。','',
 '请求账本：'+json.dumps(result['ledger'],ensure_ascii=False)+'。','',
 'GLM与DeepSeek使用独立legacy凭证；没有向第三方发送官方OpenAI凭证。原v4及更早的成绩、协议、源图和失败文件hash核对不变。细表含完整分母、错误阶段、节点/字形问题和文字锚点位置偏差；没有重新计算14项图像指标，也没有构造综合分。','',
 '[机器审计和完整逐页表](./FINAL_AUDIT.json)；[本轮验收范围](./SCOPE.json)；[OpenAI位置诊断](./OPENAI_ALIGNMENT.json)。','',
 '本轮不证明任意模型的高成功率，不是独立未见测试或DSL因果实验。']
 (N/'REPORT.md').write_text('\n'.join(lines)+'\n')
 save(N/'ACTIVE_HANDOFF.json',{'status':'audited','pid':None,'report':str(N/'REPORT.md'),'audit':str(N/'FINAL_AUDIT.json'),'legacy_probes_finished':True,'original_scores_readonly':True})
 print(json.dumps({'summaries':models,'ledger':result['ledger']},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
