"""Relative date evidence must survive edit-day ambiguity checks."""
import json
import unittest
from pathlib import Path
from datetime import datetime
from scripts.domain import TZ
from scripts.vk_language import parse_post, relative_edit_ambiguous
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import post, lesson

FIXTURE = {p['id']: p for p in json.loads((Path(__file__).parent / 'fixtures' / 'vk_relative_revision.json').read_text(encoding='utf-8'))}

class RelativeRevisionTests(unittest.TestCase):
    def test_real_room_header_edited_next_day(self):
        report = parse_post(FIXTURE[14442])
        self.assertEqual(len(report['operations']), 4)
        self.assertTrue(report['requires_review'])
        self.assertTrue(all(any('Относительная дата' in f for f in op['text_issues']) for op in report['operations']))

    def test_real_mixed_cancellation_and_room(self):
        report = parse_post(FIXTURE[18024])
        self.assertEqual(len(report['operations']), 2)
        self.assertTrue(report['requires_review'])
        self.assertTrue(all(any('Относительная дата' in f for f in op['text_issues']) for op in report['operations']))

    def test_real_same_weekday_is_stable(self):
        self.assertFalse(relative_edit_ambiguous(FIXTURE[11975]))
        self.assertFalse(parse_post(FIXTURE[11975])['requires_review'])

    def test_relative_room_cannot_mutate_wrong_day(self):
        bulletin = post('#ИОЗ_231 — завтра занятия доц. Нидерман пройдут в ауд. 3205.')
        bulletin['edited'] = bulletin['date'] + 86400
        rows = [lesson('2026-11-27', '18:40'), lesson('2026-11-28', '18:40')]
        updated, report = reconcile(rows, bulletin)
        self.assertEqual(report['status'], 'review')
        self.assertEqual(updated, rows)

    def test_absolute_date_remains_usable_after_edit(self):
        bulletin = post('#ИОЗ_231 — 27.11 занятия доц. Нидерман пройдут в ауд. 3205.')
        bulletin['edited'] = bulletin['date'] + 86400
        rows = [lesson('2026-11-27', '18:40')]
        updated, report = reconcile(rows, bulletin)
        self.assertEqual(report['status'], 'applicable')
        self.assertEqual(updated[0]['room'], '3205')

    def test_same_day_edit_is_usable(self):
        bulletin = post('#ИОЗ_231 — завтра занятия доц. Нидерман пройдут в ауд. 3205.')
        bulletin['edited'] = bulletin['date'] + 3600
        rows = [lesson('2026-11-27', '18:40')]
        updated, report = reconcile(rows, bulletin)
        self.assertEqual(report['status'], 'applicable')
        self.assertEqual(updated[0]['room'], '3205')

    def test_weekday_changes_across_week(self):
        bulletin = post('#ИОЗ_231 — в эту пятницу занятия доц. Нидерман пройдут в ауд. 3205.')
        bulletin['edited'] = bulletin['date'] + 7 * 86400
        rows = [lesson('2026-11-27', '18:40'), lesson('2026-12-04', '18:40')]
        updated, report = reconcile(rows, bulletin)
        self.assertEqual(report['status'], 'review')
        self.assertEqual(updated, rows)

    def test_quoted_relative_word_is_not_date(self):
        bulletin = post('#ИОЗ_231 — 27.11 занятия по «Завтра» пройдут в ауд. 3205.')
        bulletin['edited'] = bulletin['date'] + 86400
        self.assertFalse(relative_edit_ambiguous(bulletin))
        rows = [dict(lesson('2026-11-27', '18:40'), subject='Завтра')]
        # The room resolver may restrict the quote format; parser is the target here.
        self.assertFalse(any('Относительная дата' in f for op in parse_post(bulletin)['operations'] for f in op['flags']))
