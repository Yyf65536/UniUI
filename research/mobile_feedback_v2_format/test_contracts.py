import unittest
from datetime import timedelta
from copy import deepcopy
from .feedback import apply_patch,runtime_accept
from .window import require_dispatch,END,WindowClosed
from .schema import check_style_kind
from viewport_v3.errors import ContractError

class Contracts(unittest.TestCase):
    def test_spacing_patch_preserves_payload_and_rejects_font(self):
        local={'locals':[{'group_id':'g','root':{'id':'r','kind':'column','style':{},'children':[{'id':'t','kind':'text','text':'Keep me','style':{'fontSize':16}}]}}]}
        diag={'targets':[{'node':'r','allowed_fields':['paddingLeft'],'subtree_ids':['r','t'],'text_ids':['t']}],'source_text_boxes':{'t':[10,0,30,20]}}
        op={'patches':[{'node':'r','field':'paddingLeft','before':None,'after':10}]}
        changed=apply_patch(local,op,diag)
        self.assertEqual(changed['locals'][0]['root']['children'],local['locals'][0]['root']['children'])
        bad=deepcopy(op);bad['patches'][0]['field']='fontSize'
        with self.assertRaises(ValueError):apply_patch(local,bad,diag)
        capture=lambda x:{'diagnostics':{'dslTextFragments':[{'id':'t','lineBoxes':[[x,0,x+20,20]]}]}}
        self.assertTrue(runtime_accept(capture(0),capture(10),{'issues':[]},{'issues':[]},diag,op)[0])
        self.assertFalse(runtime_accept(capture(10),capture(0),{'issues':[]},{'issues':[]},diag,op)[0])
        self.assertFalse(runtime_accept(capture(0),capture(10),{'issues':[]},{'issues':[{'code':'overflow','node':'t'}]},diag,op)[0])

    def test_type_mapping_contract(self):
        check_style_kind('checkbox',{'color':'#000'},'c')
        with self.assertRaises(ContractError):check_style_kind('button',{'color':'#000'},'b')
        with self.assertRaises(ContractError):check_style_kind('column',{'fontSize':12},'v')

    def test_deadline_covers_tier_escalation(self):
        require_dispatch(32768,END-timedelta(minutes=15))
        with self.assertRaises(WindowClosed):require_dispatch(32768,END-timedelta(minutes=14))
        with self.assertRaises(WindowClosed):require_dispatch(393216,END-timedelta(hours=2))
        with self.assertRaises(WindowClosed):require_dispatch(32768,END)

if __name__=='__main__':unittest.main()
