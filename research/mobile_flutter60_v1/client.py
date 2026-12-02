"""Original official transport with new cohort, stage, concurrency and night guards."""
from datetime import datetime,timezone
import fcntl,re
from .common import *
from mobile_responses_v5.client import Client as OfficialClient,FrozenClient
from html_generation_v5.length_policy_v2 import stream_deadline_seconds
from viewport_v3_live.client import StopRun
START=datetime.fromisoformat('2026-11-20T18:00:00+08:00')
END=datetime.fromisoformat('2026-11-21T09:00:00+08:00')
class WindowClosed(BaseException):pass
def window(cap=32768,now=None):
 now=now or datetime.now(timezone.utc)
 if now<START or (END-now).total_seconds()<=stream_deadline_seconds(MODEL,cap)+240:
  raise WindowClosed('NIGHT_WINDOW_OR_HEADROOM')
class Client(OfficialClient):
 def check(self,stage,body):
  assert self.run_root.resolve()==N.resolve()
  match=re.fullmatch(r'p(\d+)-(declarui-components-\d{2}|declarui-code-[0-3]|direct-code-[0-1]|position-patch-v1)',stage)
  assert match and match[1] in PAGES,'OUTSIDE_STAGE_SCOPE'
  arm='feedback' if match[2]=='position-patch-v1' else match[2].split('-')[0]
  assert self.root.resolve()==(N/'pages'/match[1]/arm/'api').resolve()
  assert not (N/'DISPATCH_STOP.json').exists(),'PEER_STOP'
  FrozenClient.check(self,stage,body);window()
 def event(self,value):
  with (N/'dispatch.lock').open('a') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX)
   if value.get('event')=='started':
    window(value['wire_max_tokens'])
    if (N/'DISPATCH_STOP.json').exists():raise StopRun('PEER_STOP')
    events=[json.loads(s) for s in (N/'ALL_REQUESTS.jsonl').read_text().splitlines()] if (N/'ALL_REQUESTS.jsonl').exists() else []
    closed={e['request_id'] for e in events if e['event'] in ('completed','failed')}
    assert sum(e['event']=='started' and e['request_id'] not in closed for e in events)<2,'MAX_CONCURRENCY_TWO'
   if value.get('outcome') in ('policy_refusal','credential_balance_permission','model_mismatch','hard_context_limit','provider_budget_limit'):
    save(N/'DISPATCH_STOP.json',dict(reason=value['outcome']))
   return FrozenClient.event(self,dict(value,provider='deepseek_official',endpoint='https://api.deepseek.com/responses',wire_model='deepseek-flash'))

