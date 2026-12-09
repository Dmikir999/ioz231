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

    def test_explicit_group_transfer_can_confirm_a_staged_workbook_edit(self):
        bulletin = post('#ИОЗ_231, #ИОЗ_232 — занятия доц. Нидерман и проф. Черненькой '
                        'перенесены с пятницы 11.12: для группы ИОЗ-231 на пятницу 27.11 '
                        'пройдут на V паре занятие проф. Черненькой и на VI паре занятие доц. Нидерман; '
                        'для группы ИОЗ-232 во вторник 24.11 пройдут на VII паре занятие доц. Нидерман '
                        'и на VIII паре занятие проф. Черненькой. Это будут зачётные занятия.')
        first = row('2026-12-11', '20:10', 'first', teacher='Проф. С.В. Черненькая')
        second = row('2026-12-11', '18:40', 'second')
        moved_first = dict(first, date='2026-11-27', time='15:40', teacher='Проф. С.В. Черененькая')
        moved_second = dict(second, date='2026-11-27', time='17:10')
        reference = row('2026-12-01', '15:40', 'reference', teacher=first['teacher'])
        later = [moved_first, moved_second, reference]
        snapshots = [(self.stamp-3600, [first, second, reference]), (self.stamp-600, [moved_second, reference]),
                     (self.stamp-480, [moved_second, reference]), (self.stamp+60, later)]
        rows, notices, links = apply_verified_changes(later, [bulletin], excel_history=snapshots)
        self.assertFalse(notices)
        self.assertEqual(len(links), 1)
        self.assertEqual([(r['date'], r['time'], r['previous_time']) for r in rows if r['id'] != 'reference'],
                         [('2026-11-27', '15:40', '20:10'), ('2026-11-27', '17:10', '18:40')])
        conflict = dict(moved_first, teacher='Проф. Н.Н. Иванов')
        rows, notices, links = apply_verified_changes(
            later, [bulletin], excel_history=[snapshots[0], snapshots[1],
                                             (self.stamp-480, [moved_second, conflict, reference]), snapshots[-1]])
        self.assertFalse(links)
        self.assertEqual(len(notices), 1)
        self.assertEqual(rows, later)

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
