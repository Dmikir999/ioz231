"""Archive clauses stay linked to dates; unlike dates are not paired by order."""
from datetime import datetime
import json
from pathlib import Path
import unittest

from scripts.domain import TZ
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class RecurringSameDayTests(unittest.TestCase):
    def test_archive_clause_labels(self):
        cases = json.loads((Path(__file__).parent / 'fixtures/vk_same_day_repeated.json').read_text())
        for case in cases:
            with self.subTest(id=case['id']):
                ref = dict(id=case['id'], date=case['date'], text=f"Группа {case['group']}\n{case['line']}")
                parsed = parse_post(ref)
                self.assertFalse(parsed['unparsed'])
                ops = parsed['operations']
                if case['same_day_dates']:
                    days = case['same_day_dates']
                    self.assertEqual([(o['source_date'], o['destination_date']) for o in ops],
                                     [(day, day) for day in days])
                    self.assertFalse(parsed['requires_review'])
                else:
                    self.assertEqual(len(ops), 1)
                    self.assertTrue(parsed['requires_review'])
                for op in ops:
                    self.assertEqual(op['groups'], [case['group']])
                    self.assertEqual(op['source_pairs'], case['source_pairs'])
                    self.assertEqual(op['destination_pairs'], case['destination_pairs'])

    def test_reconciliation_is_atomic_and_ignores_neighboring_lessons(self):
        case = post('#ИОЗ_231 — 11.11, 25.11 (среда) занятия доц. Нидерман '
                    'пройдут на VIII паре (вместо VII)')
        case['date'] = int(datetime(2026, 9, 1, tzinfo=TZ).timestamp())
        a = lesson('2026-11-11', '18:40')
        b = lesson('2026-11-25', '18:40')
        other = lesson('2026-11-25', '15:40', 'Доц. А.Ю. Челнокова')
        base = [a, b, other]
        rows, summary = reconcile(base, case)
        self.assertEqual(summary['status'], 'applicable', summary)
        self.assertEqual([(r['date'],r['time']) for r in rows[:2]],
                         [('2026-11-11','20:10'),('2026-11-25','20:10')])
        self.assertEqual(rows[2], other)
        for incomplete in ([a, other], [a, b, dict(other, time='20:10')]):
            rows, summary = reconcile(incomplete, case)
            self.assertEqual(summary['status'], 'review', summary)
            self.assertEqual(rows, incomplete)

    def test_rejects_bad_weekday_or_uncertain_preamble(self):
        branch = '#ИОЗ_231 — 11.11, 26.11 (среда) занятия доц. Нидерман пройдут на VIII паре (вместо VII)'
        a = lesson('2026-11-11', '18:40')
        b = lesson('2026-11-26', '18:40')
        for wording, base in ((branch,[a,b]),
                              ('Предварительно\n'+branch.replace('26.11','25.11'),[a,dict(b,date='2026-11-25')])):
            case = post(wording)
            case['date'] = int(datetime(2026, 9, 1, tzinfo=TZ).timestamp())
            rows, summary = reconcile(base, case)
            self.assertEqual(summary['status'], 'review', summary)
            self.assertEqual(rows, base)
