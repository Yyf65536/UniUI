"""One authorized off-peak window, checked before every physical attempt."""
from datetime import datetime,timezone
from copy import deepcopy
from mobile_en20_v2.group import Client as Previous
from html_generation_v5.length_policy_v2 import stream_deadline_seconds
from viewport_v3_live.client import StopRun

END=datetime.fromisoformat('2026-11-16T09:00:00+08:00')

class WindowClosed(BaseException):pass

def require_dispatch(cap=32768,now=None):
    current=now or datetime.now(timezone.utc)
    # Includes the stream's deadline plus one blocked HTTP read and drain buffer.
    reserve=stream_deadline_seconds('deepseek-v4.1-flash',cap)+240
    if (END-current).total_seconds()<=reserve:raise WindowClosed('CUTOFF_HEADROOM_RESERVED')

class Client(Previous):
    def check(self,stage,body):
        if (self.run_root/'DISPATCH_STOP.json').exists():raise StopRun('PEER_STOP_DRAIN_ONLY')
        super().check(stage,body);require_dispatch()

    def event(self,value):
        if value.get('event')=='started':require_dispatch(value['wire_max_tokens'])
        return super().event(value)

    def call(self,stage,body,images,start_tier=0):
        body=deepcopy(body)
        body['input'][0]['content'].append(dict(type='input_text',text='All supplied reference screenshots are already cropped to the application-only viewport. Do not add an OS status bar, clock, battery strip, system navigation bar, or safe-area inset. Render the supplied canvas directly; the host renderer adds no system chrome.'))
        return super().call(stage,body,images,start_tier)
