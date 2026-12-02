from .common import *
from . import prompts
from .client import window,WindowClosed,START,END
from mobile85_feedback_v17.engine import measure,available
from mobile_feedback_v17.render import Emitter
from PIL import Image,ImageChops
import shutil,datetime,ast

def main():
 assert not (N/'PROTOCOL.json').exists()
 for f in Path(__file__).parent.glob('*.py'):ast.parse(f.read_text())
 for t in (START-datetime.timedelta(seconds=1),END):
  try:window(now=t)
  except WindowClosed:pass
  else:raise AssertionError('OUTSIDE_WINDOW_ALLOWED')
 sources=read(N/'SOURCES.json');old={(r['page'],r['arm']):r for r in read(N/'HISTORICAL_ROWS.json')['rows']};checks=[]
 for i,p in enumerate(('21','86','91')):
  e=sources[p];w,h=e['receipt']['canvas'];(body,bind),ptg=prompts.generation(p,'offline fixture')
  assert f'Canvas is exactly {w} by {h}' in body['input'][0]['content'][0]['text'] and ptg['E']==[]
  body,_=prompts.repair(p,'fixture','fixture');assert f'Keep the {w}x{h} canvas' in body['input'][0]['content'][0]['text']
  dest=N/'preflight'/p;dest.mkdir(parents=True,exist_ok=False);src=Path(old[p,'full']['render_folder'])
  shutil.copyfile(src/'GeneratedScreen.tsx',dest/'GeneratedScreen.tsx')
  emitter=Emitter(dict(labels=[],controls=[],basis='preflight only'),N/'workers'/str(i%2)/'expo',port=8971+i%2)
  result=measure(dest,e,emitter)
  assert available(result),result
  cap=read(dest/'render/GeneratedScreen.json');im=Image.open(dest/'render/GeneratedScreen.png').convert('RGB');prior=Image.open(src/'render/GeneratedScreen.png').convert('RGB')
  assert list(im.size)==[w,h] and cap['typechecked'] and not cap['pageErrors']
  parity=im.size==prior.size and ImageChops.difference(im,prior).getbbox() is None
  assert parity,'HISTORICAL_RENDER_PIXEL_DRIFT:'+p
  checks.append(dict(page=p,canvas=[w,h],typechecked=True,exact_rgb_pixel_parity=True,new_api_calls=0));print(checks[-1],flush=True)
 for p in PAGES:
  e=sources[p];assert e['receipt']['reference_sha256']==sha(e['receipt']['reference'])
 save(N/'PREFLIGHT.json',dict(passed=True,rows=checks,outside_window_rejected=True,source_contracts_unchanged=True,all60_same_frozen_sources=True,paid_calls=0))
if __name__=='__main__':main()
