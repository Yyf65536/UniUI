import unittest
from mobile_feedback_v17.evidence import bind

def txt(i,t):return dict(id=i,kind='text',text=t,style={})
def box(i,t,y):return dict(source_ocr_id=i,text=t,canonical_box=[0,y,100,y+12])
def col(i,*children):return dict(id=i,kind='column',style={},children=list(children))

class BindingTests(unittest.TestCase):
    def test_repeated_text_distinct_occurrences(self):
        n=col('root',txt('a','Same caption'),txt('b','Same caption'))
        b=bind(n,[box('s1','Same caption',0),box('s2','Same caption',40)])
        self.assertEqual(b['a']['source_ocr_ids'],['s1']);self.assertEqual(b['b']['source_ocr_ids'],['s2'])
    def test_missing_occurrence_does_not_duplicate_anchor(self):
        n=col('root',txt('a','Same caption'),txt('b','Same caption'))
        b=bind(n,[box('s1','Same caption',0)])
        self.assertNotIn('a',b);self.assertNotIn('b',b)
    def test_context_resolves_only_supported_occurrence(self):
        n=col('root',txt('a','Same caption'),txt('middle','Middle unique'),txt('b','Same caption'))
        b=bind(n,[box('s1','Middle unique',0),box('s2','Same caption',40)])
        self.assertNotIn('a',b);self.assertEqual(b['b']['source_ocr_ids'],['s2'])
    def test_parent_cannot_claim_rank_sibling(self):
        n=col('root',txt('rank','1'),col('content',txt('title','A sufficiently long title')))
        b=bind(n,[box('s1','1',0),box('s2','A sufficiently long title',40)])
        self.assertEqual(b['content']['source_ocr_ids'],['s2'])
    def test_glyph_overflow_can_shrink_but_never_grow(self):
        from mobile_feedback_v17.repair import geometry_nonregression
        def issue(bottom):return {'issues':[dict(code='GLYPH_OUTSIDE_OWNERSHIP',node='t',group='g',actual_line_box=[0,80,40,bottom],expected_region=[0,0,100,100])]}
        self.assertTrue(geometry_nonregression(issue(120),issue(110)))
        self.assertFalse(geometry_nonregression(issue(110),issue(120)))

class PixelIdentityTests(unittest.TestCase):
    def test_only_identical_position_and_pixels_bypass_ocr_jitter(self):
        from mobile_feedback_v17.measurement import unchanged
        from copy import deepcopy
        a={'_text_pixel_fingerprints':{'x':{'dom':[1,2,3,4],'bounds':[0,0,5,6],'sha256':'abc'}}}
        b=deepcopy(a);self.assertTrue(unchanged(a,b,'x'))
        b['_text_pixel_fingerprints']['x']['sha256']='changed';self.assertFalse(unchanged(a,b,'x'))
        b=deepcopy(a);b['_text_pixel_fingerprints']['x']['dom'][0]=2;self.assertFalse(unchanged(a,b,'x'))
        self.assertFalse(unchanged({}, {}, 'x'))

class UnderlineTests(unittest.TestCase):
    def test_input_anchor_is_required_and_leaf_content_is_preserved(self):
        from pathlib import Path
        from copy import deepcopy
        from viewport_v4.common import ROOT,read
        from mobile_feedback_v17.underlines import repair
        from viewport_v8.feedback_v5 import protected
        n=ROOT/'outputs/mobile-feedback20-development-v14-20261116'
        f=Path(read(n/'pages/15/RESULT.json')['render_folder']);entry=read(n/'SOURCES.json')['15']
        local=read(f/'local.json');capture=read(f/'render/GeneratedScreen.json')
        revised,proof=repair(local,entry,capture)
        from mobile_feedback_v17.measurement import attach
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            attached,measured=attach(entry,local,capture,f/'render/GeneratedScreen.png',Path(temp))
            revised_attached,proof_attached=repair(local,attached,measured)
        self.assertEqual(revised,revised_attached);self.assertEqual(proof,proof_attached)
        self.assertEqual(len(proof['targets']),3);self.assertEqual(protected(local),protected(revised))
        self.assertTrue(all(abs(c['after']-(c['before'] or 0))<=24 for c in proof['changes']))
        self.assertTrue(all(0<=c['after']<=48 for c in proof['changes'] if c['field'].startswith('padding')))
        unbound=deepcopy(local)
        def visit(node):
            if node['kind']=='input':node['placeholder']='unmatched input evidence'
            for child in node.get('children',[]):visit(child)
        for group in unbound['locals']:visit(group['root'])
        result,rejected=repair(unbound,entry,capture)
        self.assertEqual(result,unbound);self.assertFalse(rejected['changes'])

class AutoWidthAxisTests(unittest.TestCase):
    def test_only_single_undeclared_width_control_is_reoriented(self):
        from copy import deepcopy
        from viewport_v4.common import ROOT,read
        from mobile_feedback_v17.repair import axis_repair
        n=ROOT/'outputs/mobile-feedback20-e2e-v16-20261116'
        sh=read(n/'pages/15/initial/shallow.json');lo=read(n/'pages/15/initial/local.json');entry=read(n/'SOURCES.json')['15']
        a,b,p=axis_repair(sh,lo,entry)
        self.assertEqual([(x['node'],x['after']) for x in p['changes']],[('g04__root','column')])
        explicit=deepcopy(lo);explicit['locals'][-1]['root']['children'][0]['style']['width']=329
        self.assertFalse(axis_repair(sh,explicit,entry)[2]['changes'])
        multiple=deepcopy(lo);multiple['locals'][-1]['root']['children'].append(dict(id='test_extra',kind='separator',style=dict(width=1,height=1)))
        self.assertFalse(axis_repair(sh,multiple,entry)[2]['changes'])

if __name__=='__main__':unittest.main()
