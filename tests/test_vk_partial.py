"""A disputed group annotation is never sufficient evidence by itself."""
from datetime import date
import unittest
from unittest.mock import patch

from scripts.vk_production import apply_verified_changes
from scripts.xlsx_reader import parse_xlsx
from tests import test_vk_group_transfers as transfers

PERIODS = [(date(2026, 12, 1), date(2026, 12, 30))]
POST = transfers.DatedGroupTransferTests.bulletin
STAMP = POST['date']
CELLS = {
    7: {'C': 'ИОЗ-231', 'D': 'ИОЗ-232'},
    26: {'A': 'Вт', 'B': '18:40-20:00', 'C': 'История (пр.) 22.12 для группы ИОЗ-222 Доц. А.Ю. Челнокова Ауд. 3213'},
    46: {'A': 'Чт', 'B': '15:40-17:00', 'C': 'Логика (пр.) 24.12 для группы ИОЗ-231 Проф. С.В. Черненькая Ауд. 3213'},
    48: {'B': '17:10-18:30', 'C': 'История (пр.) 24.12 для группы ИОЗ-221 Доц. А.Ю. Челнокова Ауд. 3213'},
}


def read(cells):
    evidence = []
    with patch('scripts.xlsx_reader._sheet_rows', return_value=cells):
        rows, warnings = parse_xlsx(b'', '4иоз', PERIODS, {'minimum_lessons': 1}, scope_evidence=evidence)
    assert not warnings
    return rows, evidence


class PartialTransferTests(unittest.TestCase):
    def setUp(self):
        self.rows, self.notes = read(CELLS)
        self.complete, _ = read({**CELLS, 48: dict(CELLS[48], C=CELLS[48]['C'].replace('ИОЗ-221', 'ИОЗ-231'))})
        old = [dict(r, date='2026-12-29', id='prior'+str(i), time=t, end=end)
               for i, (r, (t, end)) in enumerate(zip(self.complete, [('20:10','21:30'), ('18:40','20:00')]))]
        self.other = dict(self.complete[1], date='2026-12-01', id='older')
        for snapshot in (old, self.complete, self.rows):
            snapshot.insert(0, self.other)
        self.timeline = [(STAMP - 1200, old), (STAMP + 1200, self.complete), (STAMP + 7200, self.rows)]

    def apply(self, **kw):
        options = dict(entries=self.rows, posts=[POST], periods=PERIODS, excel_history=self.timeline,
                       scope_evidence=self.notes)
        return apply_verified_changes(**{**options, **kw})

    def test_exact_identity_and_repeated_import(self):
        self.assertEqual(len(self.rows), 2)
        log = []
        rows, notices, urls = self.apply(journal=log)
        self.assertFalse(notices)
        self.assertEqual(len(urls), 1)
        self.assertEqual([r['id'] for r in rows], [r['id'] for r in self.complete])
        self.assertEqual([r['previous_time'] for r in rows[1:]], ['20:10', '18:40'])
        self.assertEqual(len(log), 2)
        self.assertEqual(rows[2]['excel_scope_note'], 'ИОЗ-221')
        self.assertEqual(rows[2]['source'], 'vk')
        self.assertEqual(self.apply(previous_schedule=rows), (rows, [], urls))
        self.assertEqual(len(self.rows), 2)

    def test_corrected_excel_replaces_assisted_row_without_duplication(self):
        previous, _, links = self.apply()
        timeline = self.timeline + [(STAMP + 9000, self.complete)]
        rows, notices, urls = self.apply(entries=self.complete, previous_schedule=previous,
                                         excel_history=timeline, scope_evidence=[])
        self.assertEqual(urls, links)
        self.assertFalse(notices)
        self.assertEqual([r['id'] for r in rows], [r['id'] for r in self.complete])
        self.assertTrue(all(r['source'] == 'base' for r in rows))
        self.assertFalse(any('excel_scope_note' in r for r in rows))

    def test_never_infer_from_missing_or_conflicting_evidence(self):
        peer, own = self.notes
        for changes in (
            dict(scope_evidence=[]), dict(scope_evidence=[own]), dict(scope_evidence=[peer, own, own]),
            dict(scope_evidence=[peer, dict(own, room='3405')]),
            dict(scope_evidence=[peer, dict(own, teacher='Иванов')]),
            dict(scope_evidence=[dict(peer, scope_note='ИОЗ-242'), own]),
            dict(excel_history=self.timeline[1:]), dict(excel_history=self.timeline[::2]),
            dict(posts=[dict(POST, edited=STAMP + 3000)]),
            dict(posts=[POST, dict(POST, id=20515, date=STAMP+3000,
                                   text='#ИОЗ_231 — занятие доц. Челноковой 24.12 отменено.')]),
            dict(entries=[*self.rows, dict(self.complete[2], teacher='Иванов', id='other')]),
            dict(entries=[*self.rows, dict(self.complete[2], time='16:59', id='other')]),
            dict(entries=[*self.rows, dict(self.complete[2], date='2026-12-28', id='other')]),
        ):
            with self.subTest(changes=changes.keys()):
                rows, notices, links = self.apply(**changes)
                self.assertNotIn('https://vk.com/wall-70091881_20514', links)
                self.assertTrue(any(n['post_id'] == 20514 for n in notices))
                self.assertFalse(any(r.get('excel_scope_note') for r in rows))
