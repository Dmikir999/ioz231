import unittest
from copy import deepcopy
from tests.test_vk_reconcile import post, lesson
from scripts.vk_context_audit import evaluate

class AuditTests(unittest.TestCase):
    def test_context_resolves_parser_flag_without_mutation(self):
        base=[lesson('2026-12-11','20:10')]
        original=deepcopy(base)
        p=post('#ИОЗ_231 — занятие доц. Нидерман перенесено с пятницы 11.12 на пятницу 27.11, VII пара.')
        result=evaluate(base,[p])
        self.assertEqual(result['automatic_rate'],1)
        self.assertTrue(result['rows'][0]['parser_review'])
        self.assertEqual(base,original)

    def test_ambiguity_remains_review(self):
        base=[lesson('2026-12-11','18:40'),lesson('2026-12-11','20:10')]
        p=post('#ИОЗ_231 — занятие доц. Нидерман перенесено с пятницы 11.12 на пятницу 27.11, VII пара.')
        result=evaluate(base,[p])
        self.assertEqual(result['automatic_rate'],0)
        self.assertEqual(result['counts'],{'review':1})
        self.assertTrue(result['review_reasons'])

    def test_latest_edit_and_other_group(self):
        base=[lesson('2026-11-27','18:40')]
        p=post('#ИОЗ_231 — занятие доц. Нидерман пройдёт 27.11 на VIII паре.')
        q=dict(p,edited=1,text='#ИОЗ_231 — занятие доц. Нидерман пройдёт 27.11 на VII паре.')
        other=dict(p,id=1000,text=p['text'].replace('231','232'))
        result=evaluate(base,[q,p,other])
        self.assertEqual(result['total'],1)
        self.assertEqual(result['automatic_rate'],1)
