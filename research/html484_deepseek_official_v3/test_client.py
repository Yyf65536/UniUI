"""Offline transport identity, retry, credential and provenance checks."""
import ast, json, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from html484_deepseek_v1.test_client import Checks as PreviousChecks
from html_generation_v5.length_client_v2 import wire_body as previous_wire_body
from html_generation_v5.length_policy_v2 import LADDERS
from . import client as official
from viewport_v4.common import save, sha
from uniui.llm import provider_messages
from viewport_v3_live.client import StopRun


class Checks(PreviousChecks):
    def fixture(self, *args, **kwargs):
        c, body, calls = super().fixture(*args, **kwargs)
        c.__class__ = official.Client
        complete = c.transport.raw.complete
        def mapped(*a, **kw):
            value = complete(*a, **kw)
            c.transport.raw.last_response_model = official.RESPONSE_MODEL
            return value
        c.transport.raw.complete = mapped
        return c, body, calls

    def test_official_model_guard_precedes_credentials(self):
        with patch.object(official, 'credentials', side_effect=AssertionError('SECRET_READ')):
            with self.assertRaisesRegex(AssertionError, 'ONLY_DEEPSEEK_AUTHORIZED'):
                official.Client('/unused', 'gpt-5.6-luna', '/unused')

    def test_other_official_model_still_stops_whole_run(self):
        with TemporaryDirectory() as root:
            c,body,calls = self.fixture(root,['ok'])
            complete = c.transport.raw.complete
            def wrong(*args,**kwargs):
                result = complete(*args,**kwargs)
                c.transport.raw.last_response_model = 'deepseek-v4-pro'
                return result
            c.transport.raw.complete = wrong
            with self.assertRaisesRegex(StopRun,'model_mismatch'):c.call('p2-full',body,[])
            self.assertEqual(len(calls),1)
            self.assertTrue((Path(root)/'PROVIDER_STOP.json').exists())

    def test_prompt_images_and_budget_ladder_unchanged(self):
        with TemporaryDirectory() as root:
            _, body, _ = self.fixture(root, [])
            for cap in LADDERS[official.MODEL]:
                before = previous_wire_body(body, cap)
                after = official.wire_body(body, cap)
                self.assertEqual(after.pop('thinking'), {'type': 'enabled'})
                self.assertEqual(after.pop('model'), official.WIRE_MODEL)
                before.pop('model')
                self.assertEqual(before, after)

    def test_sdk_alias_only_and_endpoint_pinned(self):
        calls = []
        sdk = SimpleNamespace(base_url=official.BASE + '/', chat=SimpleNamespace(
            completions=SimpleNamespace(create=lambda **kw: calls.append(kw))))
        kw = dict(model=official.MODEL, reasoning_effort='low',
                  extra_body={'thinking': {'type': 'enabled'}}, messages=['original'], max_tokens=32768)
        official.AliasCompletions(sdk).create(**kw)
        self.assertEqual(calls, [dict(kw, model=official.WIRE_MODEL)])
        sdk.base_url = 'https://gateway.example.invalid/v1'
        with self.assertRaisesRegex(AssertionError, 'OFFICIAL_ENDPOINT_ONLY'):
            official.AliasCompletions(sdk)

    def test_receipts_identify_actual_official_destination(self):
        with TemporaryDirectory() as root:
            c, body, _ = self.fixture(root, ['ok'])
            c.call('p2-full', body, [])
            started = next(e for e in c.events() if e['event'] == 'started')
            receipt = json.loads(Path(started['request_file']).read_text())
            self.assertEqual(receipt['endpoint'], official.ENDPOINT)
            self.assertEqual(receipt['wire_model'], official.WIRE_MODEL)
            for event in c.events():
                self.assertEqual(event['provider'], 'deepseek_official')
                self.assertEqual(event['endpoint'], official.ENDPOINT)

    def test_only_receipt_fields_differ_in_call_implementation(self):
        def method(path):
            cls = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.ClassDef) and n.name == 'Client')
            return next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'call')
        old = method(Path('research/html_generation_v5/length_client_v2.py'))
        new = method(Path(official.__file__))
        for node in ast.walk(new):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'dict':
                names = {k.arg for k in node.keywords}
                if {'endpoint', 'wire_model', 'provider', 'prompt'} <= names:
                    node.keywords = [k for k in node.keywords if k.arg not in ['provider', 'wire_model']]
                    old_node = next(n for n in ast.walk(old) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                                    and n.func.id == 'dict' and {'endpoint', 'prompt'} <= {k.arg for k in n.keywords})
                    for k in node.keywords:
                        if k.arg == 'endpoint':k.value = next(v.value for v in old_node.keywords if v.arg == 'endpoint')
        original_expected = next(n for n in ast.walk(old) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='expected' for t in n.targets))
        changed_expected = next(n for n in ast.walk(new) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='expected' for t in n.targets))
        self.assertEqual(ast.dump(changed_expected.value), "Name(id='RESPONSE_MODEL', ctx=Load())")
        changed_expected.value = original_expected.value
        self.assertEqual(ast.dump(old, include_attributes=False), ast.dump(new, include_attributes=False))

    def test_credentials_reject_gateway_and_world_readable_file(self):
        with TemporaryDirectory() as directory:
            p = Path(directory)/'official.env'
            p.write_text('DEEPSEEK_API_KEY=OFFLINE_TEST_SECRET\nDEEPSEEK_BASE_URL=https://gateway.example.invalid/v1\n')
            p.chmod(0o600)
            with patch.object(official, 'CREDENTIALS', p):
                with self.assertRaisesRegex(AssertionError, 'OFFICIAL_ENDPOINT_ONLY'):official.credentials()
                p.write_text('DEEPSEEK_API_KEY=OFFLINE_TEST_SECRET\n');p.chmod(0o644)
                with self.assertRaisesRegex(AssertionError, 'OWNER_ONLY'):official.credentials()

    def test_actual_stream_adapter_preserves_messages_and_usage(self):
        with TemporaryDirectory() as directory:
            root = Path(directory);old,body,_ = self.fixture(root,[])
            supplement = root/'OFFICIAL.json'
            save(supplement,dict(endpoint=official.ENDPOINT,wire_model=official.WIRE_MODEL,expected_response_model=official.RESPONSE_MODEL))
            p = json.loads(old.manifest.read_text())
            p.update(official_protocol=str(supplement),input_bindings={str(supplement):sha(supplement)})
            save(old.manifest,p)
            captured = []
            chunk = SimpleNamespace(model=official.RESPONSE_MODEL,usage=SimpleNamespace(model_dump=lambda:dict(prompt_tokens=10,completion_tokens=2)),
                                    choices=[SimpleNamespace(index=0,delta=SimpleNamespace(content='{"ok":true}',reasoning_content=None),finish_reason='stop')])
            class Stream(list):
                def close(self):pass
            def create(**kw):captured.append(kw);return Stream([chunk])
            sdk = SimpleNamespace(base_url=official.BASE+'/',close=lambda:None,
                                  chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
            with patch.object(official,'credentials',return_value='OFFLINE_TEST_SECRET'), \
                 patch.object(official,'OpenAI',return_value=sdk) as constructor, \
                 patch.object(official,'DefaultHttpxClient'):
                client = official.Client(root/'actual',official.MODEL,old.manifest)
                text,raw = client.call('p2-official',body,[]);client.close()
            self.assertEqual(text,'{"ok":true}')
            self.assertEqual(captured[0]['model'],official.WIRE_MODEL)
            self.assertEqual(captured[0]['messages'],provider_messages(official.wire_body(body,32768)['messages'],'openai_chat'))
            self.assertEqual(captured[0]['stream_options'],{'include_usage':True})
            self.assertEqual(raw['usage']['output_tokens'],2)
            self.assertEqual(constructor.call_args.kwargs['base_url'],official.BASE)
            self.assertEqual(constructor.call_args.kwargs['max_retries'],0)


if __name__ == '__main__':unittest.main()
