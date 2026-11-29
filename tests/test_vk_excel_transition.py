import unittest

from scripts.vk_production import apply_verified_changes
from tests.test_vk_production import row
from tests.test_vk_reconcile import post


class ExcelTransitionTests(unittest.TestCase):
    def setUp(self):
        self.bulletin = post('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        self.stamp = self.bulletin['date']
        self.old = [row('2026-12-11', '20:10', 'source')]
        self.new = [row('2026-11-27', '18:40', 'destination')]

    def replay(self, snapshots):
        return apply_verified_changes(self.new, [self.bulletin], previous_base=self.new,
                                      excel_history=snapshots)

    def assert_review(self, snapshots):
        result, notices, applied = self.replay(snapshots)
        self.assertEqual(result, self.new)
        self.assertEqual(len(notices), 1)
        self.assertFalse(applied)

    def test_confirm_transition_even_with_multiple_newer_excel_versions(self):
        result, notices, applied = self.replay([
            (self.stamp + 60, self.new),
            (self.stamp - 60, self.new),
            (self.stamp - 3600, self.old),
        ])
        self.assertFalse(notices)
        self.assertEqual(len(applied), 1)
        self.assertEqual(result[0]['id'], 'destination')
        self.assertEqual(result[0]['previous_date'], '2026-12-11')
        self.assertEqual(result[0]['previous_time'], '20:10')

    def test_do_not_skip_a_version_with_an_independent_destination_lesson(self):
        self.assert_review([
            (self.stamp - 3600, self.old),
            (self.stamp - 180, self.old + self.new),
            (self.stamp - 60, self.new),
        ])

    def test_disallow_an_unrelated_historical_transition(self):
        self.assert_review([(self.stamp - 172800, self.old), (self.stamp - 90000, self.new)])

    def test_do_not_skip_latest_conflicting_excel_version(self):
        self.assert_review([
            (self.stamp - 3600, self.old),
            (self.stamp - 60, self.new),
            (self.stamp + 60, self.old + self.new),
        ])

    def test_two_different_versions_with_the_same_timestamp_are_insufficient(self):
        self.assert_review([(self.stamp - 60, self.old), (self.stamp - 60, self.new)])
