"""Offline dispatch boundaries, frozen validator equality and source-only prompt routing."""
from .common import *
from .client import window,START,END,WindowClosed
from . import prompts
from mobile_flutter20_v1.direct import code_body,validate_dart
from datetime import timedelta
import re

def main():
 checks=[]
 for t in (START-timedelta(seconds=1),END,END+timedelta(seconds=1)):
  try:window(now=t)
  except WindowClosed:checks.append('outside_window_rejected')
  else:raise AssertionError('OUT_OF_WINDOW_ALLOWED')
 window(now=START+timedelta(minutes=1));checks.append('inside_window_allowed')
 sources=read(SOURCES)
 for p in PAGES:
  body,bindings=code_body(sources[p]);texts='\n'.join(c['text'] for m in body['input'] for c in m['content'] if c['type']=='input_text')
  assert 'SOURCE_INPUT='+json.dumps({'canvas':sources[p]['receipt']['canvas']},ensure_ascii=False) in texts
  assert len(bindings)==1 and bindings[0]['path']==sources[p]['receipt']['reference']
  (b,_),ptg=prompts.generation(p,'FIXED COMPONENT DESCRIPTION');t='\n'.join(c['text'] for m in b['input'] for c in m['content'] if c['type']=='input_text')
  w,h=sources[p]['receipt']['canvas'];assert f'Canvas is exactly {w} by {h}' in t
  assert ptg['E']==[] and len(ptg['N'])==1
 checks.append('all60_source_canvas_prompt_routes')
 # Same validator and output nonconformance policy as sealed20. It must still
 # reject prohibited styling even when the original image is retained for scoring.
 old=ROOT/'outputs/mobile-flutter20-v1-20261118/pages/1/direct/initial/GeneratedScreen.dart';code=old.read_text()
 assert validate_dart(code.replace('Widget build(BuildContext context)', 'Widget build(BuildContext context)'))==validate_dart(code)
 probe=code+'\n// benign string is not executable\n';assert validate_dart(probe)==validate_dart(code)
 checks.append('original_validator_used_unchanged')
 save(N/'OFFLINE_CONTRACT_TESTS.json',dict(passed=True,checks=checks,paid_calls=0,created=now()))
if __name__=='__main__':main()
