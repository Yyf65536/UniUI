"""One official request validates stricter icon wire on saved page373 navigation.
The exact prior ledger prefix counts against the same48-call phase cap.
All text/tree/actions and existing styles must be byte-equivalent after lowering;
only missing explicit icon font metrics may be added. No new screenshot run.
"""
import fcntl,os,math
from copy import deepcopy
from PIL import Image
from .common import *
from .strict_wire import local_schema,lower_local,audit_icon_metrics
from .contracts import check_local
from viewport_v3_live import run as base
from viewport_v3_live.transport_recovery import Client
from viewport_v3_bounded.compiler import compile_validated
from viewport_v3.pipeline import compose,evidence_binding
from viewport_v3.errors import parse_json
SOURCE=OUT/'spacing-replay-1/page-373/candidate-1'
LIVE=OUT/'openai-1';PROBE=OUT/'icon-contract-probe-1'

def wire_group(root,gid):
 def node(n):
  out=deepcopy(n);out['id']=n['id'].removeprefix(gid+'__');out['style']=[{'key':k,'value':v} for k,v in n.get('style',{}).items()]
  if 'children'in n:out['children']=[node(c) for c in n['children']]
  if n['kind'] in ('button','checkbox'):
   for k in ('action','disabled'):out.setdefault(k,None)
  return out
 return {'style':[{'key':k,'value':v} for k,v in root['style'].items()],'children':[node(c) for c in root['children']]}

def run():
 assert read(LIVE/'PROGRESS.json')['status']=='completed'
 PROBE.mkdir(exist_ok=False)
 with (PROBE/'process.lock').open('a') as f:
  fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  (PROBE/'requests.jsonl').write_bytes((LIVE/'requests.jsonl').read_bytes())
  source=read(B/'geometry-feedback-1/SOURCES.json')['373'];pre=source['preflight'];groups=pre['groups'];canvas=pre['canvas'];chunk=[g for g in groups if g['id']=='g01']
  sh=read(B/'geometry-feedback-1/page-373/shallow.json');local=read(SOURCE/'local.json');old=deepcopy(next(x['root'] for x in local['locals'] if x['group_id']=='g01'))
  sub=dict(sh,groups=[g for g in sh['groups'] if g['id']=='g01'])
  reference=Path(source['receipt']['reference']);crop=PROBE/'g01.png'
  with Image.open(reference) as im:
   b=chunk[0]['box'];im.crop([math.floor(b[0]),math.floor(b[1]),math.ceil(b[2]),math.ceil(b[3])]).save(crop)
  body,images=base.body('local',chunk,canvas,[('canonical application viewport',reference),('canonical g01 crop',crop)],shallow=sub)
  body['text']['format']['schema']=local_schema(chunk)
  body['input'][0]['content'].append({'type':'input_text','text':'STRICT ICON CONTRACT PROBE. Reproduce the following existing accepted navigation exactly: same node IDs, tree, semantic fields, actions and ALL existing style values. Only missing icon fontSize,lineHeight,color may be supplied explicitly. Icon style now is {fontSize,lineHeight,color,extras:[{key,value}]}; extras preserve old width/height and other styles. Existing explicit fontSize must be retained; missing lineHeight should match actual glyph metrics without clipping. Every other node style remains the sparse array. Do not shrink text, change spacing, remove content or add controls. Existing canonical input: '+__import__('json').dumps(old,ensure_ascii=False)+'\nOld wire ids do not contain g01__: '+__import__('json').dumps(wire_group(old,'g01'),ensure_ascii=False)})
  save(PROBE/'PROTOCOL.json',{'page':'373','group_ids':['g01'],'max_new_requests':1,'max_physical_requests_including_this_round_history':48,
     'historical_prefix_sha256':sha(LIVE/'requests.jsonl'),'historical_prefix_bytes':(LIVE/'requests.jsonl').stat().st_size,
     'source_sha256':sha(SOURCE/'local.json'),'new_wire_sha256':sha(Path(__file__).parent/'strict_wire.py'),'typography_and_content_immutable':True,
     'purpose':'live compatibility of tightened icon contract, not a new cohort score'})
  save(PROBE/'PROGRESS.json',{'status':'running','pid':os.getpid()})
  client=Client(PROBE,48)
  try:
   text,raw=client.call('p373-icon-contract-v1',body,images);(PROBE/'response.txt').write_text(text)
   value,errors=parse_json(text,'local');assert not errors,errors
   corrected,trace=lower_local(value,chunk,sub);base.check(check_local(corrected,sub,chunk));new=corrected['locals'][0]['root']
   restored=deepcopy(new);adds=[]
   def compare(a,b):
    if a['kind']=='icon':
     for k in ('fontSize','lineHeight','color'):
      if k not in b.get('style',{}) and k in a.get('style',{}):adds.append({'node':a['id'],'key':k,'value':a['style'].pop(k)})
    assert set(a)==set(b)
    for x,y in zip(a.get('children',[]),b.get('children',[])):compare(x,y)
   compare(restored,old);assert restored==old,'UNAUTHORIZED_CHANGE'
   for x in local['locals']:
    if x['group_id']=='g01':x['root']=new
   code,proof,_=compile_validated(sh,local,groups,canvas,response_binding=evidence_binding(groups,canvas));u,_=compose(sh,local,groups,canvas)
   save(PROBE/'local.json',local);save(PROBE/'unified-dsl.json',u);save(PROBE/'COMPILE_PROOF.json',proof);(PROBE/'GeneratedScreen.tsx').write_text(code)
   result=render(PROBE,u);save(PROBE/'RESULT.json',{'passed':result['geometry_check_passed'],'strict_wire_passed':True,'semantic_tree_and_existing_styles_unchanged':True,'added_explicit_metrics':adds,'issues':result['issues']})
   save(PROBE/'PROGRESS.json',{'status':'completed','pid':None})
  except Exception as exc:
   save(PROBE/'PROGRESS.json',{'status':'stopped','pid':None,'error':type(exc).__name__+':'+str(exc)});raise
  finally:client.close()
if __name__=='__main__':run()
