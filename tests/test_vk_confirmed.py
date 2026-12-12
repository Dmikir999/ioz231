import json
import unittest
from copy import deepcopy
from datetime import date
from pathlib import Path

from scripts.group_context import GroupContext
from scripts.vk_confirmed import already_reflected


class ConfirmedBulletinTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).parent / 'fixtures/vk_multigroup_real_20261211.json'
        case = next(c for c in json.loads(path.read_text())['cases'] if c['group'] == 'ИЯЗ-231')
        self.context = GroupContext(case['group'], {int(k): tuple(v) for k, v in case['pairs'].items()})
        self.periods = [tuple(map(date.fromisoformat, p)) for p in case['periods']]
        self.post = next(p for p in case['posts'] if p['id'] == 20382)
        self.rows = case['entries']
        self.target = next(e for e in self.rows if e['date'] == '2026-12-21' and e['time'] == '15:40')

    def confirmed(self):
        return already_reflected(self.post, self.rows, self.periods, self.context)

    def test_confirm_without_reapplying(self):
        before = deepcopy(self.rows)
        self.assertTrue(self.confirmed())
        self.assertEqual(self.rows, before)

    def test_missing_or_conflicting_destination(self):
        self.rows.remove(self.target)
        self.assertFalse(self.confirmed())
        self.rows.append(dict(self.target, room='3404'))
        self.assertFalse(self.confirmed())
        self.rows.append(dict(self.target, id='extra'))
        self.assertFalse(self.confirmed())

    def test_original_lesson_still_present(self):
        for name, day in [('Леонтьев', '03'), ('Корчагин', '09'), ('Шаповал', '03')]:
            with self.subTest(name=name):
                row = next(e for e in self.rows if name in e['teacher'])
                self.rows.append(dict(row, id='original', date='2026-11-' + day))
                self.assertFalse(self.confirmed())
                self.rows.pop()

    def test_unverified_scope(self):
        self.assertFalse(already_reflected(dict(self.post, attachments=[{}]), self.rows,
                                           self.periods, self.context))
        self.post['text'] = self.post['text'].replace('ИЯЗ_231', 'ИОЗ_231')
        self.assertFalse(self.confirmed())
