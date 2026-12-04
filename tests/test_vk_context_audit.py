import unittest
from copy import deepcopy
from tests.test_vk_production import row
from tests.test_vk_reconcile import post
from scripts.vk_context_audit import evaluate

class AuditTests(unittest.TestCase):
    def test_context_resolves_parser_flag_without_mutation(self):
        base=[row('2026-12-11','20:10','source')]
        original=deepcopy(base)
        p=post('#ИОЗ_231 — занятие доц. Нидерман перенесено с пятницы 11.12 на пятницу 27.11, VII пара.')
        result=evaluate(base,[p])
        self.assertEqual(result['automatic_rate'],1)
        self.assertTrue(result['rows'][0]['parser_review'])
        self.assertEqual(base,original)

    def test_ambiguity_remains_review(self):
        base=[row('2026-12-11','18:40','first'),row('2026-12-11','20:10','second')]
        p=post('#ИОЗ_231 — занятие доц. Нидерман перенесено с пятницы 11.12 на пятницу 27.11, VII пара.')
        result=evaluate(base,[p])
        self.assertEqual(result['automatic_rate'],0)
        self.assertEqual(result['counts'],{'review':1})
        self.assertTrue(result['review_reasons'])

    def test_latest_edit_and_other_group(self):
        base=[row('2026-11-27','18:40','source')]
        p=post('#ИОЗ_231 — занятие доц. Нидерман пройдёт 27.11 на VIII паре.')
        q=dict(p,edited=1,text='#ИОЗ_231 — занятие доц. Нидерман пройдёт 27.11 на VII паре.')
        other=dict(p,id=1000,text=p['text'].replace('231','232'))
        result=evaluate(base,[q,p,other])
        self.assertEqual(result['total'],1)
        self.assertEqual(result['automatic_rate'],0)
        self.assertEqual(result['counts'],{'confirmed':1})

    def test_applicable_with_wrong_destination_is_not_counted_as_correct(self):
        base = [row('2026-12-11', '20:10', 'source')]
        bulletin = post('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        actual = evaluate(base, [bulletin])['rows'][0]['changes']
        wrong = [dict(actual[0], time='20:10')]
        result = evaluate(base, [bulletin], expected={str(bulletin['id']): wrong})
        self.assertEqual(result['automatic_rate'], 1)
        self.assertEqual(result['verified_automatic_rate'], 0)
        self.assertEqual(result['verification'], {'incorrect_automatic': 1})

    def test_expected_publication_missed_by_group_filter_is_in_denominator(self):
        base = [row('2026-12-11', '20:10', 'source')]
        bulletin = post('Занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        result = evaluate(base, [bulletin], expected={str(bulletin['id']): []})
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['verification'], {'missed': 1})
        self.assertEqual(result['verified_automatic_rate'], 0)
