"""The archive sometimes announces an Excel change without stating the new slot."""
import json
from pathlib import Path
import unittest

from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class UndatedNoticeTests(unittest.TestCase):
    def test_real_notices_keep_context_without_implying_a_new_slot(self):
        cases = json.loads((Path(__file__).parent / 'fixtures/vk_undated_notices.json').read_text())
        for case in cases:
            with self.subTest(id=case['post']['id']):
                parsed = parse_post(case['post'])
                self.assertEqual(parsed['unparsed'], [])
                op, = parsed['operations']
                self.assertEqual(op['type'], 'notice')
                self.assertEqual(op['groups'], case['groups'])
                self.assertEqual(op['source_pairs'], case['pairs'])
                self.assertEqual(op['teachers'], case['teachers'])
                self.assertFalse(op['source_dates'] or op['destination_dates'] or op['destination_pairs'])
                self.assertTrue(parsed['requires_review'])

    def test_undated_target_notice_does_not_move_matching_lessons(self):
        rows = [lesson('2026-10-05', '09:00'), lesson('2026-10-12', '09:00')]
        actual, report = reconcile(rows, post('#ИОЗ_231 — в расписание понедельников '
                                             'в сентябре и октябре внесены необходимые изменения на I-II парах.'))
        self.assertEqual(actual, rows)
        self.assertEqual(report['status'], 'review', report)
        self.assertEqual([op['type'] for op in report['operations']], ['notice'])

    def test_relative_week_without_details_never_guesses_a_lesson(self):
        rows = [lesson('2026-12-01', '18:40')]
        actual, report = reconcile(rows, post('#ИОЗ_231 — в расписание на следующей '
                                             'неделе внесён ряд уточнений.'))
        self.assertEqual(actual, rows)
        self.assertEqual(report['status'], 'review', report)
        self.assertEqual([op['type'] for op in report['operations']], ['notice'])

    def test_notices_do_not_match_negation_or_generic_changes(self):
        for sentence in ('в расписание понедельников не внесены необходимые изменения на I-II парах.',
                         'в расписание понедельников не были внесены необходимые изменения.',
                         'в список студентов внесены необходимые изменения.',
                         'Даты исторических событий уточнены.'):
            with self.subTest(sentence=sentence):
                parsed = parse_post(post('#ИОЗ_231 — ' + sentence))
                self.assertNotIn('notice', [op['type'] for op in parsed['operations']])
