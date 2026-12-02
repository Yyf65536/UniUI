"""Authorized new window and bounded empty-answer retries; no prompt changes."""
from datetime import datetime,timezone
from pathlib import Path
import json,time
from mobile228_feedback_v17.window import Client as FrozenWindowClient,WindowClosed
from mobile_responses_v5.client import FrozenClient,ENDPOINT,WIRE_MODEL
from mobile228_feedback_v17.common import read,save,sha,now
from html_generation_v5.length_policy_v2 import stream_deadline_seconds
from viewport_v3_live.client import StopRun

START=datetime.fromisoformat('2026-11-17T18:00:00+08:00')
END=datetime.fromisoformat('2026-11-18T09:00:00+08:00')

def require_dispatch(cap=32768,now=None):
    current=now or datetime.now(timezone.utc)
    if current<START:raise WindowClosed('BEFORE_AUTHORIZED_NIGHT_WINDOW')
    if (END-current).total_seconds()<=stream_deadline_seconds('deepseek-v4.1-flash',cap)+240:
        raise WindowClosed('CUTOFF_HEADROOM_RESERVED')

def empty_terminal(e):
    if e.get('event')!='completed' or e.get('outcome')!='unexpected_terminal':return False
    p=e.get('response_file')
    if not p:return False
    r=read(p)
    if r.get('model')!=WIRE_MODEL or r.get('status')!='completed':return False
    if any(r.get(k) for k in ['error','incomplete_details','moderation','content_filters']):return False
    if r.get('transport',{}).get('finish_reason')!='stop':return False
    for m in r.get('output',[]):
        for c in m.get('content',[]):
            if c.get('type')!='output_text' or c.get('text','').strip():return False
    return True

class Client(FrozenWindowClient):
    def events(self):
        # A read-only retry-control view: original bytes/outcomes remain unchanged.
        result=[]
        for e in super().events():
            if empty_terminal(e):e=dict(e,event='failed',retryable=True)
            result.append(e)
        return result

    def check(self,stage,body):
        if (self.run_root/'DISPATCH_STOP.json').exists():raise StopRun('PEER_STOP_DRAIN_ONLY')
        FrozenClient.check(self,stage,body);require_dispatch()

    def event(self,value):
        if value.get('event')=='started':require_dispatch(value['wire_max_tokens'])
        if value.get('outcome')=='policy_refusal':save(self.run_root/'PROVIDER_STOP.json',dict(outcome='policy_refusal',stage=value.get('stage')))
        return FrozenClient.event(self,dict(value,provider='deepseek_official',endpoint=ENDPOINT,wire_model=WIRE_MODEL))

    def call(self,stage,body,images,start_tier=0):
        # FrozenWindowClient appends the exact old prompt/OS-crop instructions.
        while True:
            raw_events=super().events()
            previous=[e for e in raw_events if e.get('logical_call')==stage and e.get('event') in ['completed','failed']]
            if previous and empty_terminal(previous[-1]):
                terminal=previous[-1]
                starts=[e for e in raw_events if e.get('event')=='started' and e['stage']==terminal['stage']]
                if len(starts)>=3:raise StopRun('EMPTY_TERMINAL_ATTEMPTS_EXHAUSTED')
                require_dispatch(terminal['wire_max_tokens'])
                time.sleep([5,15][len(starts)-1])
            try:return super().call(stage,body,images,start_tier)
            except StopRun:
                raw_events=super().events()
                matching=[e for e in raw_events if e.get('logical_call')==stage and e.get('event') in ['completed','failed']]
                if not matching or not empty_terminal(matching[-1]):raise
                terminal=matching[-1]
                starts=[e for e in raw_events if e.get('event')=='started' and e['stage']==terminal['stage']]
                stop=self.root/'STOP.json'
                if len(starts)>=3 or not stop.exists():raise
                recorded=read(stop)
                if recorded.get('outcome')!='unexpected_terminal' or recorded.get('response_file')!=terminal['response_file']:raise
                # Preserve, then remove only the specifically eligible empty-answer stop.
                archive=self.root/('STOP.empty-'+terminal['request_id']+'.json')
                assert not archive.exists();stop.rename(archive)
                save(self.root/('RETRY.empty-'+terminal['request_id']+'.json'),dict(stage=stage,request_id=terminal['request_id'],stop_archive=str(archive),response_sha256=sha(terminal['response_file']),attempts_so_far=len(starts),max_physical_attempts=3,classification='retryable_empty_completed_response_cause_unknown',created=now()))
