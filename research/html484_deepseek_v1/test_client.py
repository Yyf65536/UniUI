"""Offline request identity, refusal, cap and resume tests; no credentials."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest,json
from html50_deepseek_v1 import test_client as previous
from viewport_v3_live.client import StopRun
from .client import Client,install


class Checks(previous.Checks):
    def fixture(self,*args,**kwargs):
        c,b,calls=super().fixture(*args,**kwargs);c.__class__=Client;install();return c,b,calls

    def test_serving_abort_retries_same_request(self):
        with TemporaryDirectory() as root,patch('html_generation_v5.length_client_v2.time.sleep'):
            c,b,calls=self.fixture(root,[RuntimeError('Inference engine abort. Finish reason: [UNKNOWN].'),'ok'])
            c.call('p2-full',b,[]);self.assertEqual(len(calls),2);self.assertEqual(calls[0],calls[1])
            c.call('p2-full',b,[]);self.assertEqual(len(calls),2)

    def test_refusal_never_retries_or_stops_unrelated_pages(self):
        with TemporaryDirectory() as root:
            c,b,calls=self.fixture(root,[RuntimeError('Output data may contain inappropriate content.')])
            with self.assertRaises(StopRun):c.call('p2-full',b,[])
            self.assertEqual(len(calls),1);self.assertTrue((c.root/'STOP.json').exists())
            self.assertFalse((Path(root)/'PROVIDER_STOP.json').exists())
            self.assertEqual(c.events()[-1]['outcome'],'policy_refusal')

    def test_funds_stop_entire_queue(self):
        with TemporaryDirectory() as root:
            c,b,calls=self.fixture(root,[RuntimeError('insufficient balance')])
            with self.assertRaises(StopRun):c.call('p2-full',b,[])
            self.assertTrue((Path(root)/'PROVIDER_STOP.json').exists());self.assertEqual(len(calls),1)


if __name__=='__main__':unittest.main()
