from copy import deepcopy
from pathlib import Path
from viewport_v4.common import ROOT,OUT as V4,B,read,save,sha,verify,render
from viewport_v4.topology import flow,validate
from viewport_v4.compiler import compose,compile_rn
from viewport_v4.gates import gate
N=ROOT/'outputs/viewport-v5-layout-crossmodel-20261105'
PAGES=['373','21','159','129','2','177']

def existing_topology(pre):
 pre=deepcopy(pre)
 fixes=[];sx=pre['canvas'][0]/pre['native_size'][0];sy=pre['canvas'][1]/pre['native_size'][1]
 for group in pre['groups']:
  a,b,c,d=group['native_core_box'];core=[a*sx,b*sy,c*sx,d*sy];oldbox=list(group['box']);box=list(oldbox)
  box=[min(box[0],core[0]),min(box[1],core[1]),max(box[2],core[2]),max(box[3],core[3])]
  group['core_box']=core;group['box']=box;group['native_box']=[box[0]/sx,box[1]/sy,box[2]/sx,box[3]/sy]
  if box!=oldbox:fixes.append({'id':group['id'],'previous_box':oldbox,'source_exact_box':box,'reason':'include original native core; repair rounding/snap inconsistency before model generation'})
 pre['source_precision_corrections']=fixes;g=deepcopy(pre['groups'])
 for item in g:item['core_box']=item['box']
 t=flow(g)
 def boxes(n):
  n['box']=n['core_box']
  for c in n.get('children',[]):boxes(c)
 boxes(t);t['box']=[0,0,*pre['canvas']]
 pre['topology']={'flow':t,'layers':[],'review_sha256':None}
 validate(pre['topology'],pre['groups'],pre['canvas']);return pre

def main():
 verify();assert (N/'preparation-error-1/STOP.json').exists()
 preserve={str(p):sha(p) for p in V4.rglob('*') if p.is_file()}
 assert read(N/'PRESERVED_V4.json')==preserve
 sources=read(V4/'SOURCES.json');old=read(B/'geometry-feedback-1/SOURCES.json')
 for p in ['373','21']:
  e=deepcopy(old[p]);e['preflight']=existing_topology(e['preflight'])
  mapping=read(ROOT/'outputs/uniform-viewport20-3model-20261103/INPUT_MAPPING.json')
  key=next(k for k,v in mapping.items() if v['page']==p)
  e['review']={'ocr_path':str(ROOT/f'outputs/uniform-viewport20-3model-20261103/length-continuation-4/guigroup/detection/ocr/{key}.json')}
  sources[p]=e
 save(N/'SOURCES.json',sources)
 save(N/'SCOPE.json',{'date_local':'2026-11-05','user_update':'Icons/art resources fidelity is not important; prioritize overall layout and component positions',
  'exemptions':['exact icon identity','photo/illustration/logo texture matching'],
  'still_required':['component geometry/footprints','text and functional controls','hierarchy','no overflow/clipping','no text shrinking or deletion to pass'],
  'placeholders':'supported neutral glyph or plain bounded placeholder; preserve source component position/size; never use a whole screenshot as rendered output',
  'fixed_pages':PAGES,'old_protocols_scores_unchanged':True,'original_v4_gate_superseded_for_artwork_only':True,
  'models':['glm-5.3-flash','deepseek-v4.1-flash'],'physical_cap_per_model':40,'max_output_tokens':16384,
  'sdk_retries':0,'connection_attempts_including_history':3,'connection_backoff_seconds':[5,15],
  'corrections_per_batch':1,'length_retry':False,'other_provider_error':'stop and preserve',
  'scope':'development stability test on known pages; not a new20x3 benchmark or a guarantee on arbitrary models'})
 # Missing artwork is waived, but page129's missing share control is structural:
 # add a source-positioned neutral glyph button; retain every existing node/style.
 row=next(r for r in read(V4/'FINAL_AUDIT.json')['rows'] if r['page']=='129')
 src=Path(row['folder']);sh=read(src/'shallow.json');local=read(src/'local.json')
 root=next(x['root'] for x in local['locals'] if x['group_id']=='g01');before=deepcopy(root)
 root['children'].append({'id':'g01__share-placeholder-control','kind':'button','role':'share-control','layout':'row','action':'share',
  'style':{'width':24,'height':28,'alignItems':'center','justifyContent':'center'},'children':[
   {'id':'g01__share-placeholder-glyph','kind':'icon','role':'neutral-artwork-placeholder','icon':'add','style':{'fontSize':20,'lineHeight':20,'color':'#191919','width':20,'height':20}}]})
 restored=deepcopy(root);restored['children'].pop();assert restored==before
 f=N/'openai-reference-page-129';f.mkdir();u=compose(sh,local,sources['129']['preflight']);code,proof=compile_rn(u)
 for k,v in [('local',local),('shallow',sh),('unified-dsl',u),('COMPILE_PROOF',proof)]:save(f/(k+'.json'),v)
 (f/'GeneratedScreen.tsx').write_text(code);render(f,u);r=gate(u,read(f/'render/GeneratedScreen.json'));assert r['geometry_check_passed'],r['issues']
 save(f/'PATCH.json',{'source':'reviewed top-right source share control','original_nodes_styles_unchanged':True,'added_control':'g01__share-placeholder-control','placeholder_not_claimed_exact_icon':True})
 rows=read(V4/'FINAL_AUDIT.json')['rows'];checks=[]
 for row in rows:
  folder=f if row['page']=='129' else Path(row['folder']);u=read(folder/'unified-dsl.json');rr=read(folder/'render/GeneratedScreen.json')
  report=gate(u,rr);assert report['geometry_check_passed'] and rr['typechecked'] is True
  checks.append({'page':row['page'],'folder':str(folder),'geometry_passed':True,'glyphs_clipped':False,'artwork_fidelity_gate':False,
    'claim':'layout envelope validated; fine source alignment reported separately, not inferred from no-overflow'})
 save(N/'OPENAI_LAYOUT_READINESS.json',{'rows':checks,'layout_probe_allowed':True,'reason':'user excludes artwork fidelity; missing share control restored as bounded neutral placeholder',
       'complete_source_content_or_pixel_fidelity_asserted':False})
 save(N/'ACTIVE_HANDOFF.json',{'status':'prepared','pid':None,'scope':str(N/'SCOPE.json')})
 print('OpenAI layout reference6/6; source share control restored; legacy probes allowed')
if __name__=='__main__':main()
