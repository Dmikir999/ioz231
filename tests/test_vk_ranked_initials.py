"""Regression: explicit initials must constrain automatic timetable mutations."""
import unittest
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class RankedInitialsTests(unittest.TestCase):
    def test_explicit_rank_and_initials_disambiguate_surname(self):
        # Format attested in archive posts 20482 and 20488; group and rows
        # are a controlled counterfactual, not historical Excel evidence.
        bulletin = post('Изменение аудиторий на пятницу, 11 декабря:\n'
                        '#ИОЗ_231 — занятия Доц. М.В. Сахаровой пройдут в ауд. 3305')
        op, = parse_post(bulletin)['operations']
        self.assertEqual(op['teachers'], ['Сахаровой'])
        self.assertEqual(op['teacher_evidence'], ['Доц. М.В. Сахаровой'])
        wanted = lesson('2026-12-11', '18:40', 'Доц. М.В. Сахарова')
        other = lesson('2026-12-11', '20:10', 'Доц. Н.В. Сахарова')
        rows, result = reconcile([wanted, other], bulletin)
        self.assertEqual(result['status'], 'applicable', result)
        self.assertEqual(rows[0]['room'], '3305')
        self.assertEqual(rows[1], other)

    def test_wrong_initials_never_select_unique_wrong_surname(self):
        bulletin = post('#ИОЗ_231 — 11.12 занятия доц. М.В. Сахаровой пройдут в ауд. 3305.')
        base = [lesson('2026-12-11', '18:40', 'Доц. Н.В. Сахарова')]
        rows, result = reconcile(base, bulletin)
        self.assertEqual(result['status'], 'review', result)
        self.assertEqual(rows, base)

    def test_transfer_mismatch_never_moves_other_teacher(self):
        bulletin = post('#ИОЗ_231 — занятие доц. Н.А. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        base = [lesson('2026-12-11', '20:10', 'Доц. И.А. Нидерман')]
        rows, result = reconcile(base, bulletin)
        self.assertEqual(result['status'], 'review', result)
        self.assertEqual(rows, base)

    def test_cancellation_matches_only_explicit_initials(self):
        bulletin = post('#ИОЗ_231 — 11.12 занятий доц. А.В. Сахаровой не будет.')
        wanted = lesson('2026-12-11', '18:40', 'Доц. А.В. Сахарова')
        other = lesson('2026-12-11', '20:10', 'Доц. М.В. Сахарова')
        rows, result = reconcile([wanted, other], bulletin)
        self.assertEqual(result['status'], 'applicable', result)
        self.assertTrue(rows[0]['cancelled'])
        self.assertEqual(rows[1], other)

    def test_single_initial_is_not_sufficient_for_two_matching_people(self):
        bulletin = post('#ИОЗ_231 — 11.12 занятия доц. М. Сахаровой пройдут в ауд. 3305.')
        base = [lesson('2026-12-11', '18:40', 'Доц. М.В. Сахарова'),
                lesson('2026-12-11', '20:10', 'Доц. М.А. Сахарова')]
        rows, result = reconcile(base, bulletin)
        self.assertEqual(result['status'], 'review', result)
        self.assertEqual(rows, base)

    def test_surname_first_cancellation_preserves_initials(self):
        # Original phrasing in post 20481; controlled group and timetable.
        bulletin = post('#ИОЗ_231 — 1 декабря занятий Черных О.Ю. не будет.')
        wanted = lesson('2026-12-01', '18:40', 'Доц. О.Ю. Черных')
        other = lesson('2026-12-01', '20:10', 'Доц. О.А. Черных')
        rows, result = reconcile([wanted, other], bulletin)
        self.assertEqual(result['status'], 'applicable', result)
        self.assertTrue(rows[0]['cancelled'])
        self.assertEqual(rows[1], other)
        rows, result = reconcile([other], bulletin)
        self.assertEqual(result['status'], 'review', result)
        self.assertEqual(rows, [other])

    def test_quoted_subject_does_not_supply_teacher_identity(self):
        bulletin = post('#ИОЗ_231 — 11.12 занятия доц. Сахаровой по дисциплине «Текст доц. Н.В. Сахаровой» пройдут в ауд. 3305.')
        op, = parse_post(bulletin)['operations']
        self.assertEqual(op['teacher_evidence'], ['доц. Сахаровой'])

if __name__ == '__main__':
    unittest.main()
