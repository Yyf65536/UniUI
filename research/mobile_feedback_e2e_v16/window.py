"""One authorized off-peak window, checked before every physical attempt."""
from datetime import datetime,timezone
from copy import deepcopy
from mobile_responses_v5.client import Client as Previous
from mobile_responses_v5.client import FrozenClient,ENDPOINT,WIRE_MODEL
from .common import save
from html_generation_v5.length_policy_v2 import stream_deadline_seconds
from viewport_v3_live.client import StopRun

START=datetime.fromisoformat('2026-11-16T23:20:00+08:00')
END=datetime.fromisoformat('2026-11-17T09:00:00+08:00')

class WindowClosed(BaseException):pass

def require_dispatch(cap=32768,now=None):
    current=now or datetime.now(timezone.utc)
    if current<START:raise WindowClosed('BEFORE_AUTHORIZED_NIGHT_WINDOW')
    # Includes the stream's deadline plus one blocked HTTP read and drain buffer.
    reserve=stream_deadline_seconds('deepseek-v4.1-flash',cap)+240
    if (END-current).total_seconds()<=reserve:raise WindowClosed('CUTOFF_HEADROOM_RESERVED')

class Client(Previous):
    def check(self,stage,body):
        if (self.run_root/'DISPATCH_STOP.json').exists():raise StopRun('PEER_STOP_DRAIN_ONLY')
        # Keep transport/provenance/cap checks, replacing only the old run's date.
        FrozenClient.check(self,stage,body);require_dispatch()

    def event(self,value):
        if value.get('event')=='started':require_dispatch(value['wire_max_tokens'])
        if value.get('outcome')=='policy_refusal':
            save(self.run_root/'PROVIDER_STOP.json',dict(outcome='policy_refusal',stage=value.get('stage')))
        return FrozenClient.event(self,dict(value,provider='deepseek_official',endpoint=ENDPOINT,wire_model=WIRE_MODEL))

    def call(self,stage,body,images,start_tier=0):
        body=deepcopy(body)
        body['input'][0]['content'].append(dict(type='input_text',text='All supplied reference screenshots are already cropped to the application-only viewport. Do not add an OS status bar, clock, battery strip, system navigation bar, or safe-area inset. Render the supplied canvas directly; the host renderer adds no system chrome.'))
        body['input'][0]['content'].append(dict(type='input_text',text='OUTPUT FORMAT: Return exactly one data instance matching the declared schema. The schema is a validator, not the answer. Never echo schema declarations, properties, required, additionalProperties, $defs or a top-level type field. Do not prefix or suffix the answer with schema JSON, prose, Markdown or DSML tags. For each component kind use only its declared fields and style keys; do not copy a generic union of all style keys. An undeclared key remains forbidden even with null. Container/root styles must not contain text/font/color keys; checkbox color addresses its mark only. Preserve every application label and control. Omit an optional field or use null only where the provided format permits absence; do not invent zero-valued style defaults merely to populate fields.'))
        return super().call(stage,body,images,start_tier)
