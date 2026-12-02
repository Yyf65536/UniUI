"""Offline faults in DeepSeek-only accounting; no credentials or network."""
import json,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from viewport_v4.common import save,sha
from viewport_v3_live.client import StopRun
from html_generation_v5.length_policy_v2 import LADDERS
from .client import Client


class Checks(unittest.TestCase):
    def fixture(self,root,sequence,logical_cap=10,physical_cap=20):
        root=Path(root);model='deepseek-v4.1-flash';manifest=root/'PROTOCOL.json'
        p=dict(run_root=str(root),models=[model],pages=['2'],length_ladders=LADDERS,input_bindings={},logical_cap=logical_cap,physical_cap=physical_cap)
        save(manifest,p);folder=root/'client';folder.mkdir();calls=[]
        fake=SimpleNamespace(last_transport={},last_usage=None,last_response_model=None,last_response_text='')
        def complete(messages,json_format):
            calls.append(dict(messages=messages,max_tokens=fake.max_output_tokens));item=sequence.pop(0)
            fake.last_transport={};fake.last_usage=None;fake.last_response_model=None;fake.last_response_text=''
            if isinstance(item,Exception):raise item
            fake.last_transport=dict(finish_reason='length' if item=='length' else 'stop')
            fake.last_usage=dict(prompt_tokens=10,completion_tokens=fake.max_output_tokens if item=='length' else 2)
            fake.last_response_model='deepseek-v4.1-flash-1017'
            return '' if item=='length' else '{"html":"ok"}'
        fake.complete=complete
        c=Client.__new__(Client);c.root=folder;c.run_root=root;c.model=model;c.manifest=manifest;c.protocol=p;c.manifest_sha=sha(manifest)
        c.official=False;c.key='OFFLINE_TEST_SECRET';c.transport=SimpleNamespace(raw=fake)
        body=dict(model=model,reasoning={'effort':'low'},max_output_tokens=32768,store=False,
            input=[dict(role='user',content=[dict(type='input_text',text='unchanged JSON task')])],
            text={'format':{'type':'json_schema','name':'x','strict':True,'schema':{'type':'object'}}})
        return c,body,calls

    def test_only_deepseek_before_credentials(self):
        with patch('html50_deepseek_v1.client.BaseClient.__init__',side_effect=AssertionError('credential constructor reached')):
            with self.assertRaisesRegex(AssertionError,'ONLY_DEEPSEEK_AUTHORIZED'):Client('/unused','gpt-5.6-luna','/unused')

    def test_length_replay_and_closed_global_ledger(self):
        with TemporaryDirectory() as root:
            c,b,calls=self.fixture(root,['length','ok']);c.call('p2-full',b,[]);c.call('p2-full',b,[])
            self.assertEqual([x['max_tokens'] for x in calls],[32768,65536]);self.assertEqual(calls[0]['messages'],calls[1]['messages'])
            events=[json.loads(s) for s in (Path(root)/'ALL_REQUESTS.jsonl').read_text().splitlines()]
            starts={e['request_id'] for e in events if e['event']=='started'};ends={e['request_id'] for e in events if e['event'] in ['completed','failed']}
            self.assertEqual(starts,ends);self.assertEqual(len(starts),2)

    def test_transient_retries_three_without_schema_repair(self):
        with TemporaryDirectory() as root,patch('html_generation_v5.length_client_v2.time.sleep'):
            c,b,calls=self.fixture(root,[TimeoutError('temporary timeout')]*3)
            with self.assertRaises(StopRun):c.call('p2-full',b,[])
            self.assertEqual(len(calls),3);self.assertTrue(all(x==calls[0] for x in calls))

    def test_global_caps_prevent_extra_request(self):
        for cap in ['logical_cap','physical_cap']:
            with TemporaryDirectory() as root:
                c,b,calls=self.fixture(root,['ok','ok'],**{cap:1});c.call('p2-first',b,[])
                with self.assertRaisesRegex(StopRun,'FROZEN_'):c.call('p2-second',b,[])
                self.assertEqual(len(calls),1)


if __name__=='__main__':unittest.main()
