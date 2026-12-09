import unittest
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson

class DestinationSubgroupsTests(unittest.TestCase):
    def notice(self,arms='III пара с 2-й подгруппой, IV пара с 1-й подгруппой.'):
        return dict(id=20307,owner_id=-70091881,date=1791807919,text=(
            '#ИОЗ_231 — занятия ст.пр. Тарапаты переносятся на четверг 15.10, '+arms))

    def test_explicit_destinations_preserve_subgroups_without_guessing_source(self):
        parsed=parse_post(self.notice())
        self.assertFalse(parsed['unparsed'])
        self.assertEqual([(o['subgroup'],o['destination_pairs'],o['destination_dates']) for o in parsed['operations']],
                         [('подгруппа 2',[3],['2026-10-15']),('подгруппа 1',[4],['2026-10-15'])])
        for op in parsed['operations']:
            self.assertEqual(op['type'],'transfer')
            self.assertEqual(op['source_dates'],[])
            self.assertIn('Исходная дата не указана',op['text_issues'])
        rows=[lesson('2026-10-15','15:40','Ст.пр. Тарапата')]
        updated,report=reconcile(rows,self.notice())
        self.assertEqual(report['status'],'review')
        self.assertEqual(updated,rows)

    def test_repeated_or_incomplete_subgroup_list_requires_review(self):
        for arms in ['III пара с 2-й подгруппой, IV пара с 2-й подгруппой.',
                     'III пара с 2-й подгруппой, IV пара.']:
            parsed=parse_post(self.notice(arms))
            self.assertTrue(parsed['requires_review'])
            self.assertFalse(any(not o['text_issues'] for o in parsed['operations']))
