"""An appointment must not acquire a later sentence's cancellation."""
import unittest
from scripts.vk_language import parse_post, appointment_with_cancellation

STAMP = 1774942115  # 2026-03-31 in Moscow


class AppointmentCancellationTests(unittest.TestCase):
    def test_real_19844_preserves_two_dates_and_does_not_copy_pairs(self):
        parsed = parse_post(dict(id=19844, date=STAMP, text=(
            '#ИЯЗ_241 — завтра занятия доц. Малхозовой пройдут на I-II парах. '
            'В среду 15.04 занятий не будет.')))
        self.assertFalse(parsed['unparsed'])
        first, second = parsed['operations']
        self.assertEqual((first['type'], first['destination_dates'], first['destination_pairs']),
                         ('scheduled', ['2026-04-01'], [1, 2]))
        self.assertEqual((second['type'], second['source_dates'], second['source_pairs']),
                         ('cancel', ['2026-04-15'], []))
        for op in (first, second):
            self.assertEqual(op['teachers'], ['Малхозовой'])
            self.assertEqual(op['groups'], ['ИЯЗ-241'])
        self.assertFalse(second['all_day'])

    def test_no_inheritance_from_multiple_named_teachers(self):
        value = appointment_with_cancellation(
            'Завтра занятия доц. Малхозовой и доц. Ивановой пройдут на I-II парах. '
            'В среду 15.04 занятий не будет.', '', STAMP)
        self.assertIsNone(value)

    def test_no_inheritance_from_transfer(self):
        value = appointment_with_cancellation(
            'Занятия доц. Малхозовой перенесены с 01.04 на 02.04. '
            'В среду 15.04 занятий не будет.', '', STAMP)
        self.assertIsNone(value)

    def test_current_room_uses_post_date_without_inventing_pair(self):
        item = dict(id=20268, date=1791290261, text=(
            '#ИОЗ_221, #ИОЗ_222 — сейчас занятие доц. Щулепниковой пройдёт в ауд. 3507'))
        op, = parse_post(item)['operations']
        self.assertEqual((op['type'], op['source_dates'], op['source_pairs'], op['rooms']),
                         ('room', ['2026-10-06'], [], ['3507']))

    def test_current_discussion_does_not_invent_lesson_date(self):
        from scripts.vk_language import date_values
        self.assertEqual(date_values('Сейчас уточняем, когда занятие состоится', STAMP), [])
        self.assertEqual(date_values('занятие по теме «Сейчас занятия»', STAMP), [])

    def test_real_20274_date_before_pair_keeps_destination_assignment(self):
        item = dict(id=20274, date=1791371076, text=(
            '#ИОЗ_241, подгруппу 1 — занятия доц. Башиловой перенесены со среды 16.12 '
            'на вторник 17.11 I пара и вторник 15.12 II пара. Ауд. 3421.'))
        op, = parse_post(item)['operations']
        self.assertEqual(op['destination_assignments'], [
            {'date': '2026-11-17', 'pairs': [1]}, {'date': '2026-12-15', 'pairs': [2]}])
        self.assertEqual(op['source_dates'], ['2026-12-16'])
        self.assertEqual(op['rooms'], ['3421'])
        self.assertEqual(op['subgroup'], 'подгруппа 1')

    def test_unmatched_destination_does_not_get_assignment(self):
        item = dict(date=1791371076, text=(
            '#ИОЗ_241 — занятия доц. Башиловой перенесены с 16.12 '
            'на вторник 17.11 I пара и вторник 15.12.'))
        op, = parse_post(item)['operations']
        self.assertNotIn('destination_assignments', op)

    def test_real_19776_practice_does_not_acquire_lecture_dates_or_kind(self):
        item = dict(date=1772549569, text=(
            '#СК_251м — занятия доц. Давыдова перенесены с суббот 07.03 и 06.06 '
            'и поставил две лекции на IV-е пары в субботы 25.04 и 16.05, '
            'а практические занятия на субботу 13.06, II-III пары.'))
        lecture, practice = parse_post(item)['operations']
        self.assertEqual((lecture['type'], lecture['kind'], lecture['destination_dates'],
                          lecture['destination_pairs']),
                         ('transfer', 'lecture', ['2026-04-25', '2026-05-16'], [4]))
        self.assertEqual((practice['type'], practice['kind'], practice['destination_dates'],
                          practice['destination_pairs'], practice['source_dates']),
                         ('scheduled', 'practice', ['2026-06-13'], [2,3], []))
        self.assertEqual(practice['teachers'], ['Давыдова'])
        self.assertEqual(practice['groups'], ['СК-251М'])
        self.assertTrue(lecture['text_issues'])  # Original lecture mapping still needs Excel.
