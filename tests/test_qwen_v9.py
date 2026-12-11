import json,unittest
from unittest.mock import patch
from scripts import qwen_v9 as v
from scripts.qwen_benchmark_v9 import interval
class V9Test(unittest.TestCase):
    def setUp(self):
        self.p={'id':1,'date':1796000000,'text':'#ИОЗ_231 На III пару в ауд. 3403, на IV в ауд. 3404.'}
    def event(self,quote='ауд. 3403'):
        return {'status':'изменение','events':[{'type':'назначение','trigger':'На III пару','arguments':[{'role':'аудитории','quote':quote}]}]}
    def test_exact_quote(self):
        self.assertEqual(v.locate('аб аб','аб'),[[0,2],[3,5]])
        with self.assertRaises(ValueError):v.locate('ауд. 3403','3404')
    def test_hallucination_rejected(self):
        with self.assertRaises(ValueError):v.decode(self.p,self.event('ауд. 9999'))
    def test_source_links(self):
        with patch.object(v.old,'literal_inventory',return_value={'аудитории':['3403']}):
            r=v.decode(self.p,self.event())
            self.assertEqual(v.project(self.p,r)['операции'][0]['аудитории'],['3403'])
    def test_qa_cannot_change_detection(self):
        data=[{'status':'изменение','events':[{'type':'назначение','trigger':'На III пару'}]},self.event()]
        data[1]['events'][0]['trigger']='на IV'
        def ask(*args):return {'reply':json.dumps(data.pop(0)),'finish_reason':'stop'}
        r=v.infer(self.p,'qa',ask_fn=ask)
        self.assertEqual(r['finish_reason'],'review')
        self.assertIn('changed detection',r['error'])
    def test_mixed_not_projected(self):
        a={'status':'смешанное','events':[{'type':'назначение','trigger':'На III пару','arguments':[]},{'type':'уточнение','trigger':'на IV','arguments':[]}]}
        self.assertIsNone(v.project(self.p,v.decode(self.p,a)))
    def test_links_not_flattened(self):
        def e(x,y):return {'type':'назначение','arguments':[{'role':'группы','values':[x]},{'role':'аудитории','values':[y]}]}
        r={'status':'изменение','events':[e('A','1'),e('B','2')]}
        s={'status':'изменение','events':[e('A','2'),e('B','1')]}
        self.assertNotEqual(v.rich_signature(r),v.rich_signature(s))
    def test_empty_denominator(self):
        self.assertIsNone(interval(0,0))
    def test_review_is_not_applied(self):
        r=v.infer(self.p,ask_fn=lambda *args: {'finish_reason':'length','reply':''})
        self.assertFalse(r['accepted_for_application'])
        self.assertEqual(r['finish_reason'],'review')
