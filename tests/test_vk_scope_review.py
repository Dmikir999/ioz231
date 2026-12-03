from datetime import date, datetime
import unittest

from scripts.domain import TZ
from scripts.vk_registry import build_registry
from scripts.vk_source import OWNER, active_posts, sync_history


class ScopeReviewTests(unittest.TestCase):
    periods = [(date(2026, 9, 1), date(2026, 12, 30))]
    stamp = int(datetime(2026, 11, 20, tzinfo=TZ).timestamp())

    def post(self, i, text, **fields):
        return dict(id=i, owner_id=OWNER, date=self.stamp, text=text) | fields

    def test_change_with_possible_group_scope_is_flagged_but_not_applied(self):
        posts = [
            self.post(1, 'Весь 4-й курс: пары 23 ноября отменены.'),
            self.post(2, 'Для всего потока занятия 23.11 перенесены на 24.11.'),
            self.post(3, 'Изменение аудиторий для всех групп: лекции пройдут в аудитории 3207.'),
            self.post(4, 'Для всех групп открыта запись на экскурсию.'),
            self.post(5, 'Для всех студентов группы ИОЗ-232 занятия перенесены.'),
            self.post(6, 'Отмена лекций всего потока.', date=int(datetime(2025, 11, 20, tzinfo=TZ).timestamp())),
            self.post(7, 'Все пары отменены.'),
            self.post(8, '#ИОЗ_231 — VII пара отменена.'),
        ]
        history, warnings = sync_history([], posts, lambda ids: [], self.periods)
        self.assertEqual([(p['id'], p.get('state')) for p in history],
                         [(1, 'scope_review'), (2, 'scope_review'), (3, 'scope_review'),
                          (7, 'scope_review'), (8, None)])
        self.assertEqual(len(warnings), 4)
        self.assertEqual([p['id'] for p in active_posts(history, self.periods)], [8])
        registry = build_registry(history, self.periods, [], [], [], {})
        self.assertEqual([r['status'] for r in registry], ['review'] * 4 + ['unclassified'])

    def test_edited_applied_post_with_unclear_scope_keeps_previous_evidence(self):
        original = self.post(1, '#ИОЗ_231 — VII пара отменена.')
        edited = self.post(1, 'У всего потока VII пара отменена.', edited=self.stamp+1)
        history, warnings = sync_history([original], [edited], lambda ids: [], self.periods,
                                         applied_links=['https://vk.com/wall-70091881_1'])
        self.assertEqual(history[0]['state'], 'unavailable')
        self.assertTrue(history[0]['retain_applied'])
        self.assertEqual(history[0]['unavailable_reason'], 'scope_review')
        self.assertEqual(active_posts(history, self.periods)[0]['text'], original['text'])
        self.assertIn('требуется сверка', warnings[0])
