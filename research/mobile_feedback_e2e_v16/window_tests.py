"""No credentials/network: exercise the real night wrapper and accounting."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from . import window as w
from .common import save,sha,read
from mobile_feedback_v2_format import window as old_window
from viewport_v3_live.client import StopRun

def run():
    for timestamp,allowed in [('2026-11-16T23:19:59+08:00',False),('2026-11-17T00:00:00+08:00',True),('2026-11-17T08:59:00+08:00',False),('2026-11-17T09:00:00+08:00',False)]:
        try:w.require_dispatch(now=datetime.fromisoformat(timestamp));actual=True
        except w.WindowClosed:actual=False
        assert actual==allowed
    with TemporaryDirectory() as temp:
        c=w.Client.__new__(w.Client);c.run_root=Path(temp);c.root=c.run_root/'client';c.root.mkdir()
        c.model='deepseek-v4.1-flash';c.manifest=c.run_root/'protocol.json'
        c.protocol=dict(pages=['1'],input_bindings={},physical_cap=1,logical_cap=1)
        save(c.manifest,c.protocol);c.manifest_sha=sha(c.manifest)
        with patch.object(old_window,'require_dispatch',side_effect=AssertionError('OLD_WINDOW_MUST_NOT_BE_USED')):
            c.check('p1-test',dict(model=c.model))
            event=dict(request_id='offline-test',stage='p1-test',logical_call='p1-test',wire_max_tokens=32768)
            c.event(dict(event,event='started'))
            try:c.check('p1-test',dict(model=c.model))
            except StopRun as exc:assert str(exc)=='INFLIGHT_OR_UNKNOWN_PREVIOUS_REQUEST'
            else:raise AssertionError('inflight guard missing')
            c.event(dict(event,event='completed'))
            c.check('p1-test',dict(model=c.model))
            try:c.event(dict(event,event='started',request_id='over-cap'))
            except StopRun as exc:assert str(exc)=='FROZEN_PHYSICAL_CAP'
            else:raise AssertionError('physical cap missing')
            save(c.run_root/'PROVIDER_STOP.json',dict(outcome='policy_refusal'))
            try:c.check('p1-test',dict(model=c.model))
            except StopRun as exc:assert str(exc)=='RUN_PROVIDER_STOP'
            else:raise AssertionError('provider stop missing')
        events=c.events();assert len(events)==2
        assert all(e['endpoint']=='https://api.deepseek.com/responses' and e['wire_model']=='deepseek-flash' for e in events)
    print('PASS night boundaries, actual new-date wrapper, inflight/cap/provider-stop guards and official ledger provenance; zero API calls')

if __name__=='__main__':run()
