"""A published schedule reference by itself never changes a lesson."""
import json
from pathlib import Path
import unittest

from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class ScheduleReferenceTests(unittest.TestCase):
    def test_original_references_and_target_remaps(self):
        cases = json.loads((Path(__file__).parent / 'fixtures/vk_schedule_references.json').read_text())
        rows = [lesson('2026-12-11', '20:10')]
        for case in cases:
            original = case['post']
            with self.subTest(id=original['id']):
                parsed = parse_post(original)
                self.assertEqual(parsed['unparsed'], [])
                op, = parsed['operations']
                self.assertEqual((op['type'], op['groups']), ('reference', [case['group']]))
                self.assertFalse(parsed['requires_review'])
                target = dict(original, text='#ИОЗ_231 — '+original['text'].split(' — ', 1)[1])
                actual, report = reconcile(rows, target)
                self.assertEqual(actual, rows)
                self.assertEqual(report['status'], 'irrelevant', report)

    def test_reference_does_not_hide_unconfirmed_change_or_attachment(self):
        rows = [lesson('2026-12-11', '20:10')]
        reference = '#ИОЗ_231 — расписание размещено по ссылке, вкладка «4иоз».'
        for notice in (post(reference+' Изменения вступают в силу 11.12.'),
                       dict(post(reference), attachments=[{'type': 'photo'}])):
            with self.subTest(notice=notice):
                actual, report = reconcile(rows, notice)
                self.assertEqual(actual, rows)
                self.assertEqual(report['status'], 'review', report)

    def test_separate_transfer_keeps_its_meaning(self):
        rows = [lesson('2026-12-11', '20:10')]
        notice = post('#ИОЗ_231 — расписание размещено по ссылке, вкладка «4иоз».\n'
                      'Занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        result, report = reconcile(rows, notice)
        self.assertEqual(report['status'], 'applicable', report)
        self.assertEqual((result[0]['date'], result[0]['time']), ('2026-11-27', '18:40'))
