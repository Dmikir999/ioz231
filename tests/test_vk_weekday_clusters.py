"""Weekdays qualify explicit date clusters, not every date in the announcement."""
import unittest

from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class WeekdayClusterTests(unittest.TestCase):
    def item(self, dates, group='УЧФИЛ_263'):
        return post(f'#{group} — {dates} назначены занятия Проф. О.Д. Федорова на I паре.')

    def conflicts(self, item):
        parsed=parse_post(item)
        self.assertFalse(parsed['unparsed'])
        return {op['destination_date'] for op in parsed['operations']
                if any('День недели противоречит' in f for f in op['text_issues'])}

    def test_real_post_20221_each_weekday_only_applies_to_adjacent_dates(self):
        item=self.item('28.10, 11.11, 25.11, 09.12 (среда), 15.12 (вторник), 06.11, 18.12 (пятница)')
        ops=parse_post(item)['operations']
        self.assertEqual(len(ops),7)
        self.assertTrue(all(o['destination_pairs']==[1] for o in ops))
        self.assertEqual(self.conflicts(item),set())
        self.assertEqual({o['type'] for o in ops},{'scheduled'})

    def test_true_mismatch_is_local_to_wrong_group_of_dates(self):
        item=self.item('28.10, 11.11 (среда), 15.12 (вторник), 06.11, 18.12 (четверг)')
        self.assertEqual(self.conflicts(item),{'2026-11-06','2026-12-18'})

    def test_duplicate_conflicting_labels_are_not_silently_removed(self):
        item=self.item('11.11 (среда), 11.11, 18.12 (пятница)')
        self.assertEqual(self.conflicts(item),{'2026-11-11','2026-12-18'})

    def test_unclear_scope_of_weekday_remains_conservative(self):
        item=self.item('28.10, 11.11 (среда), 15.12, 06.11 (пятница), 18.12')
        self.assertIn('2026-12-15',self.conflicts(item))

    def test_bad_weekday_prevents_all_changes_in_the_live_resolver(self):
        item=post('#ИОЗ_231 — 11.12 (пятница), 16.12 (четверг) занятия доц. Нидерман '
                  'пройдут на VIII паре в ауд. 3407.')
        rows=[lesson('2026-12-11','20:10'),lesson('2026-12-16','20:10')]
        amended,report=reconcile(rows,item)
        self.assertEqual(report['status'],'review')
        self.assertEqual(amended,rows)
        self.assertEqual(self.conflicts(item),{'2026-12-16'})
