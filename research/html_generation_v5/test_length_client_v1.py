"""Offline fault injection, no credential loading and no network calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json, unittest
from viewport_v4.common import save,sha
from viewport_v3_live.client import StopRun,TerminalBatch
from .length_client_v1 import Client,wire_body
from .length_policy_v1 import LADDERS,classify


class Checks(unittest.TestCase):
    def setup_client(self,folder,sequence):
        model='gpt-5.6-luna';file=Path(folder)/'PROTOCOL.json'
        p=dict(models=[model],pages=['1215'],length_ladders=LADDERS,input_bindings={})
        save(file,p);calls=[]
        def create(**body):
            calls.append(body);value=sequence.pop(0)
            if isinstance(value,Exception):raise value
            raw=dict(model=model,status='incomplete' if value=='length' else 'completed',usage={'input_tokens':4,'output_tokens':body['max_output_tokens'] if value=='length' else 2},
                     incomplete_details={'reason':'max_output_tokens'} if value=='length' else None,
                     output=[] if value=='length' else [{'content':[{'type':'output_text','text':'{"html":"ok"}'}]}])
            return SimpleNamespace(model_dump=lambda **_:raw)
        c=Client.__new__(Client);c.root=Path(folder);c.model=model;c.manifest=file;c.protocol=p;c.manifest_sha=sha(file);c.official=True;c.key='TEST_SECRET_ONLY'
        c.transport=SimpleNamespace(api=SimpleNamespace(responses=SimpleNamespace(create=create)))
        body=dict(model=model,reasoning={'effort':'low'},max_output_tokens=16384,store=False,
            input=[dict(role='user',content=[dict(type='input_text',text='unchanged JSON task')])],
            text={'format':{'type':'json_schema','name':'x','strict':True,'schema':{'type':'object'}}})
        return c,body,calls

    def test_escalates_and_replays(self):
        with TemporaryDirectory() as f:
            c,b,calls=self.setup_client(f,['length','ok'])
            text,_=c.call('p1215-image',b,[]);self.assertEqual(json.loads(text),{'html':'ok'})
            self.assertEqual([x['max_output_tokens'] for x in calls],[16384,32768])
            self.assertEqual(calls[0]['input'],calls[1]['input'])
            c.call('p1215-image',b,[]);self.assertEqual(len(calls),2)
            events=c.events();self.assertEqual(sum(e['event']=='started' for e in events),2)
            self.assertEqual(sum(e['event']=='length_escalation' for e in events),2) # resume reaffirms transition, not a call

    def test_hard_ceiling(self):
        with TemporaryDirectory() as f:
            c,b,calls=self.setup_client(f,['length']*4)
            with self.assertRaises(TerminalBatch):c.call('p1215-image',b,[])
            self.assertEqual(len(calls),4)

    def test_unknown_inflight_blocks(self):
        with TemporaryDirectory() as f:
            c,b,calls=self.setup_client(f,['ok']);c.event(dict(event='started',request_id='unknown'))
            with self.assertRaises(StopRun):c.call('p1215-image',b,[])
            self.assertFalse(calls)

    def test_classification(self):
        self.assertEqual(classify(error='maximum context length exceeded'),'hard_context_limit')
        self.assertEqual(classify(state={'finish_reason':'length'}),'output_length')
        self.assertEqual(classify(error='insufficient_quota'),'credential_balance_permission')
        self.assertEqual(classify(state={'finish_reason':'content_filter'}),'policy_refusal')
        self.assertEqual(classify(error='max_tokens must be less than 65536'),'provider_budget_limit')

    def test_wire_caps_and_same_input(self):
        with TemporaryDirectory() as f:
            _,b,_=self.setup_client(f,[])
            for model,ladder in LADDERS.items():
                b['model']=model;wires=[wire_body(b,cap) for cap in ladder]
                for w,cap in zip(wires,ladder):
                    self.assertEqual(w.get('max_tokens',w.get('max_output_tokens')),cap)
                key='input' if model.startswith('gpt-') else 'messages'
                self.assertTrue(all(w[key]==wires[0][key] for w in wires))


if __name__=='__main__':unittest.main()
