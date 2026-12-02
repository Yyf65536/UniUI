"""Exercise both transport adapters with fake responses and no credentials/network."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json
import httpx2 as httpx
import openai
from viewport_v4.common import ROOT,save,sha
from viewport_v3_live.client import StopRun
from .clients_v20 import OfficialClient,LegacyClient,retryable,retry_delay


def error(status, message='temporary service error', after=None):
    request=httpx.Request('POST','https://example.invalid')
    response=httpx.Response(status,request=request,headers={'retry-after':str(after)} if after else {})
    return openai.APIStatusError(message,response=response,body={'error':message})


def run():
    out=ROOT/'outputs/html-v20-retry-check-20261110';out.mkdir(exist_ok=False)
    records=[]
    for provider,klass,model in [('official',OfficialClient,'gpt-5.6-luna'),('legacy',LegacyClient,'deepseek-v4.1-flash')]:
        for scenario,failures,expected,expect_stop in [
            ('503_then_success',[error(503)],2,False),
            ('429_retry_after',[error(429,after=21)],2,False),
            ('timeout_twice',[openai.APITimeoutError(request=httpx.Request('POST','https://example.invalid')) for _ in range(2)],3,False),
            ('stream_deadline_twice',[TimeoutError('CHAT_STREAM_DEADLINE') for _ in range(2)],3,False),
            ('stream_missing_terminal',[RuntimeError('Incomplete chat model response: None') for _ in range(2)],3,False),
            ('exhaust_503',[error(503) for _ in range(3)],3,True),
            ('permission_403',[error(403)],1,True),
            ('quota_429',[error(429,'insufficient_quota')],1,True)]:
            root=out/provider/scenario;root.mkdir(parents=True)
            c=klass.__new__(klass);c.root=root;c.cap=6;c.key='offline-fixture-secret';c.expected_model=model;c.model=model
            todo=list(failures);observed=[]
            actual='deepseek-v4.1-flash-1017' if provider=='legacy' else model
            response=dict(status='completed',model=actual,usage=dict(input_tokens=1,output_tokens=1),output=[dict(content=[dict(type='output_text',text='{"ok":true}')])])
            def send(*args,**kwargs):
                observed.append(kwargs or args)
                if todo:raise todo.pop(0)
                return SimpleNamespace(model_dump=lambda **_:response) if provider=='official' else '{"ok":true}'
            c.api=SimpleNamespace(responses=SimpleNamespace(create=send))
            c.raw=SimpleNamespace(complete=send,last_transport={},last_usage=None,last_response_model=actual,last_response_text='',max_output_tokens=32768)
            body=dict(model=model,input=[dict(role='user',content=[dict(type='input_text',text='offline JSON fixture')])],reasoning=dict(effort='low'),max_output_tokens=16384,store=False,text=dict(format=dict(type='json_schema',schema=dict(type='object'))))
            waits=[];stopped=False
            with patch('html_generation_v5.clients_v20.time.sleep',side_effect=waits.append):
                try:text,_=c.call('p1492-dsl1-v1',body,[]);assert text=='{"ok":true}'
                except StopRun:stopped=True
            assert stopped==expect_stop,(provider,scenario)
            ev=c.events();starts=[e for e in ev if e['event']=='started'];closed=[e for e in ev if e['event'] in ('failed','completed')]
            assert len(observed)==len(starts)==len(closed)==expected
            assert len({e['body_sha256'] for e in starts})==1
            if scenario=='429_retry_after':assert waits==[21]
            if not stopped:
                # Transport retries leave the separate correction slot available.
                c.call('p1492-dsl1-geometry-v2',body,[])
                assert len(observed)==expected+1
                try:c.call('p1492-dsl1-v1',body,[])
                except StopRun:pass
                else:raise AssertionError('Completed request was resent')
                assert len(observed)==expected+1
            records.append(dict(provider=provider,scenario=scenario,first_slot_physical=expected,stopped=stopped,waits=waits,all_attempts_recorded=True))
    save(out/'RESULT.json',dict(status='passed',new_api_calls=0,credentials_read=False,fixtures=records,
        bindings={str(p.resolve()):sha(p) for p in [Path(__file__),Path(__file__).with_name('clients_v20.py')]}))
    print(dict(status='passed',scenarios=len(records),new_api_calls=0))


if __name__=='__main__':run()
