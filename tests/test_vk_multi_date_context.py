import unittest
from unittest.mock import patch
from tests.test_vk_reconcile import post, lesson
from scripts.vk_reconcile import reconcile, expand_explicit_cancellation
from scripts.vk_language import parse_post

class MultiDateTests(unittest.TestCase):
    def setUp(self):
        self.p=post('#ИОЗ_231 — занятие доц. Нидерман 27.11 на VII паре не состоится.')
        self.op=parse_post(self.p)['operations'][0]
        self.op.update(source_date=None,source_dates=['2026-11-27','2026-12-11'],
                       source_pairs=[7,8],source_assignments=[
                       {'date':'2026-11-27','pairs':[7]},
                       {'date':'2026-12-11','pairs':[8]}],
                       flags=['Несколько дат без однозначного назначения','Дата не указана'])
        self.base=[lesson('2026-11-27','18:40'),lesson('2026-12-11','20:10')]

    def run_case(self,base):
        with patch('scripts.vk_reconcile.parse_post',return_value={'operations':[self.op],'unparsed':[]}):
            return reconcile(base,self.p)

    def test_explicit_assignments(self):
        result,report=self.run_case(self.base)
        self.assertEqual(report['status'],'applicable',report)
        self.assertTrue(all(x['cancelled'] for x in result))

    def test_atomic_failure(self):
        base=self.base[:1]
        result,report=self.run_case(base)
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_missing_mapping(self):
        self.op.pop('source_assignments')
        self.assertEqual(expand_explicit_cancellation(self.op),[self.op])
        result,report=self.run_case(self.base)
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,self.base)

    def test_preserve_other_flags(self):
        self.op['flags'].append('Условное изменение')
        result,report=self.run_case(self.base)
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,self.base)
