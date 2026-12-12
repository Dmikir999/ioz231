"""Reproduce the reviewed bulletin with frozen Excel/VK data."""
import json
from datetime import date
from pathlib import Path
import unittest

from scripts.group_context import GroupContext
from scripts.vk_production import apply_verified_changes
from scripts.xlsx_reader import _expand_segment


def evidence(periods):
    notes = []
    for r, day, start, end, title, when, group in (
            (26, 1, '18:40', '20:00', 'культуру', '22.12', 'ИОЗ-222'),
            (48, 3, '17:10', '18:30', 'культуры', '24.12', 'ИОЗ-221')):
        segment = f'История отечественной {title} (пр.) {when} для группы {group} Доц. А.Ю. Челнокова Ауд. 3213'
        row, = _expand_segment(segment, day, start, end, r, [], periods, group)
        notes.append(dict(row, scope_note=group))
    return notes


class ReviewedTransferTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).parent / 'fixtures/vk_multigroup_real_20261211.json'
        case = next(c for c in json.loads(path.read_text())['cases'] if c['group'] == 'ИОЗ-232')
        self.context = GroupContext(case['group'], {int(k): tuple(v) for k, v in case['pairs'].items()})
        self.periods = [tuple(map(date.fromisoformat, p)) for p in case['periods']]
        self.post = next(p for p in case['posts'] if p['id'] == 20514)
        self.rows = case['entries']
        self.notes = evidence(self.periods)

    def apply(self, **kw):
        options = dict(entries=self.rows, posts=[self.post], periods=self.periods,
                       context=self.context, scope_evidence=self.notes)
        return apply_verified_changes(**{**options, **kw})

    def test_exact_transfers_and_replay(self):
        rows, notices, urls = self.apply()
        self.assertFalse(notices)
        self.assertEqual(len(rows), len(self.rows) + 1)
        self.assertEqual(self.apply(previous_schedule=rows), (rows, notices, urls))
        self.assertEqual([(r['date'], r['time'], r['room'], r['previous_time']) for r in rows
                          if r.get('change_url') in urls], [
                              ('2026-12-22', '18:40', '', '20:10'),
                              ('2026-12-22', '20:10', '3210', '18:40')])

    def test_contradictions_require_review(self):
        later = dict(self.post, id=20515, date=self.post['date'] + 100,
                     text='#ИОЗ_232 — занятие доц. Челноковой 22.12 отменено.')
        for options in (dict(posts=[dict(self.post, edited=self.post['date'] + 1)]),
                        dict(posts=[dict(self.post, text=self.post['text'].replace('22.12', '23.12'))]),
                        dict(posts=[self.post, later]), dict(scope_evidence=self.notes[:1]),
                        dict(scope_evidence=[dict(self.notes[0], room='3401'), self.notes[1]]),
                        dict(entries=[*self.rows, dict(self.rows[0], date='2026-12-22', time='18:40',
                                                      end='20:00', id='conflict')])):
            with self.subTest(keys=options.keys()):
                rows, notices, urls = self.apply(**options)
                self.assertTrue(any(n['post_id'] == 20514 for n in notices))
                self.assertFalse(any(r.get('excel_scope_note') for r in rows))
