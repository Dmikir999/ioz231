import unittest
from scripts.qwen_v9_rich_eval import signature,compare,evaluate
class RichEvaluationTest(unittest.TestCase):
    def label(self,events,category='concrete',certainty='text_only'):
        return {'category':category,'certainty':certainty,'events':events}
    def event(self,teacher,room):
        return {'type':'room','teachers':[teacher],'groups':['ИОЗ-231'],'source':{'dates':['2026-12-10']},'destination':{'rooms':[room]}}
    def test_links_not_flattened(self):
        e=[self.event('Иванова','3403'),self.event('Петрова','3405')]
        p=[self.event('Иванова','3405'),self.event('Петрова','3403')]
        self.assertNotEqual(signature(e),signature(p))
        self.assertFalse(compare(self.label(e),{'category':'concrete','events':p}))
    def test_missing_extra_duplicate(self):
        e=[self.event('Иванова','3403')]
        for p in ([],e+e):
            self.assertFalse(compare(self.label(e),{'category':'concrete','events':p}))
    def test_period_range_not_two_dates(self):
        a={'type':'mode','source':{'date_range':['2026-12-10','2026-12-12']},'destination':{'mode':'remote'}}
        b={'type':'mode','source':{'dates':['2026-12-10','2026-12-12']},'destination':{'mode':'remote'}}
        self.assertNotEqual(signature([a]),signature([b]))
    def test_role_direction(self):
        a={'type':'transfer','source':{'dates':['2026-12-10']},'destination':{'dates':['2026-12-12']}}
        b=dict(a,source=a['destination'],destination=a['source'])
        self.assertNotEqual(signature([a]),signature([b]))
    def test_mixed_notice_not_ignored(self):
        e=[self.event('Иванова','3403'),{'type':'notice','groups':['ИОЗ-232']}]
        self.assertFalse(compare(self.label(e),{'category':'concrete','events':e[:1]}))
    def test_abstention_and_ambiguous_stay_in_denominator(self):
        e=[self.event('Иванова','3403')]
        cases=[{'id':1,'label':self.label(e)},{'id':2,'label':self.label(e,certainty='ambiguous')},{'id':3,'label':self.label(None,category='unavailable',certainty='unavailable')}]
        r=evaluate(cases,{1:{'category':'concrete','events':e},2:{'category':'concrete','events':e,'abstain':True}})
        self.assertEqual(r['all_conservative']['correct'],1)
        self.assertEqual(r['all_conservative']['total'],3)
        self.assertEqual(r['concrete_conservative']['rate'],0.5)
        self.assertEqual(r['concrete_text_only']['rate'],1.)
        self.assertIsNone(r['negative']['rate'])
    def test_human_review_gate(self):
        c={'id':1,'label':self.label([],'negative')}
        with self.assertRaises(ValueError):evaluate([c],{},require_human=True)
    def test_unlabeled_and_extra_ids_rejected(self):
        with self.assertRaises(ValueError):evaluate([{'id':1,'label':None}],{})
        with self.assertRaises(ValueError):evaluate([{'id':1,'label':self.label([],'negative')}],{2:{}})
