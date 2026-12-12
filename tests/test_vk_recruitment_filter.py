import unittest
from datetime import date, datetime
from scripts.domain import TZ
from scripts.vk_source import OWNER, sync_history, clearly_unrelated_photo

class RecruitmentFilterTests(unittest.TestCase):
    periods = [(date(2026, 9, 1), date(2026, 12, 30))]
    stamp = int(datetime(2026, 11, 20, tzinfo=TZ).timestamp())

    def post(self, **fields):
        return dict(id=1, owner_id=OWNER, date=self.stamp,
                    text='❗СРОЧНАЯ ВАКАНСИЯ ДЛЯ СТУДЕНТОВ. Школа ищет учителя истории.',
                    attachments=[{'type':'photo'}]) | fields

    def test_fresh_and_cached_recruitment(self):
        post = self.post()
        self.assertTrue(clearly_unrelated_photo(post))
        history, warnings = sync_history([], [post], lambda ids: [], self.periods)
        self.assertEqual((history, warnings), ([], []))
        history, warnings = sync_history([dict(post, state='attachment_review')], [post],
                                         lambda ids: [], self.periods)
        self.assertEqual(history[0]['state'], 'irrelevant')
        self.assertFalse(warnings)

    def test_mixed_and_unknown_notices_keep_review(self):
        for post in (self.post(text=''),
                     self.post(attachments=[{'type':'doc'}]),
                     self.post(copy_history=True),
                     self.post(text=self.post()['text']+' Все пары отменены.'),
                     self.post(text=self.post()['text']+' Изменения в расписании.')):
            with self.subTest(post=post):
                self.assertFalse(clearly_unrelated_photo(post))
                history, warnings = sync_history([], [post], lambda ids: [], self.periods)
                self.assertEqual(history[0]['state'], 'attachment_review')
                self.assertTrue(warnings)

    def test_previous_applied_change_is_never_discarded(self):
        original = self.post(text='#ИОЗ_231 — VII пара отменена.', attachments=[])
        revised = self.post(edited=self.stamp+1)
        history, warnings = sync_history([original], [revised], lambda ids: [], self.periods,
                                         applied_links=['https://vk.com/wall-70091881_1'])
        self.assertEqual(history[0]['state'], 'unavailable')
        self.assertTrue(history[0]['retain_applied'])
        self.assertTrue(warnings)
