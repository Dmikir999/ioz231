import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from scripts.vk_ai import validate, shadow, route, FIELDS

class AIShadowTests(unittest.TestCase):
    def setUp(self):
        self.post={'id':1,'date':int(datetime(2026,12,10,tzinfo=ZoneInfo('Europe/Moscow')).timestamp()),
                   'text':'#ИОЗ_231 — 11 декабря занятий у Иванова не будет.'}
        self.op={k:[] for k in FIELDS}
        self.op.update(type='cancel',groups=['ИОЗ-231'],teachers=['Иванова'],
                       source_dates=['2026-12-11'],evidence=[self.post['text']],subgroup='',all_day=False)
        self.answer={'operations':[self.op],'review':False}
    def test_valid_literal(self):
        self.assertEqual(validate(self.post,self.answer),self.answer)
    def test_reject_invented_group(self):
        self.op['groups']=['ИОЗ-232']
        with self.assertRaises(ValueError): validate(self.post,self.answer)
    def test_reject_invented_date(self):
        self.op['source_dates']=['2026-12-12']
        with self.assertRaises(ValueError): validate(self.post,self.answer)
    def test_reject_invented_quote(self):
        self.op['evidence']=['не было']
        with self.assertRaises(ValueError): validate(self.post,self.answer)
    def test_reject_group_prefix(self):
        self.op['groups']=['ИОЗ-23']
        with self.assertRaises(ValueError): validate(self.post,self.answer)
    def test_reject_extra_keys(self):
        self.op['command']='write'
        with self.assertRaises(ValueError): validate(self.post,self.answer)
    def test_failure_retains_baseline(self):
        def fail(_): raise TimeoutError()
        result=shadow(self.post,fail)
        self.assertEqual(result['status'],'error')
        self.assertIsNone(result['candidate'])
        self.assertIn('operations',result['baseline'])
    def test_attachment_not_sent(self):
        self.post['attachments']=[{}]
        self.assertEqual(shadow(self.post,lambda _:self.fail('model invoked'))['status'],'unsupported')
    def test_review_routing(self):
        self.assertEqual(route(self.post,{'requires_review':True}),'review')
        self.assertEqual(route(self.post,{'requires_review':False}),'audit')
