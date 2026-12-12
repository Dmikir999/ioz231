import copy
import unittest
from unittest.mock import patch

from scripts.vk_language import ORDER_REVIEW, parse_post
from scripts.vk_live import approvals
from scripts.vk_production import apply_verified_changes

ORDERED = dict(id=777, owner_id=-70091881, date=1770800000, text=(
    '#ИОЗ_231 — занятия доц. Иванова перенесены со сред 04.03 и 29.04 на субботы 07.03 и 02.05, '
    'V-VI пары, ауд. 3205 и 3604 соответственно.'))
RELATIVE = dict(id=778, owner_id=-70091881, date=1796900197, text=(
    '#ИОЗ_231 — в субботу 19.12 пройдут занятия доц. Иванова вместо прошедшей среды. '
    'На V-VI парах. Ауд. 3405.'))
PAIR = [['transfer', ['03-04'], ['03-07'], [], [5, 6], ['T1'], ['3205'], ['ИОЗ-231']],
        ['transfer', ['04-29'], ['05-02'], [], [5, 6], ['T1'], ['3604'], ['ИОЗ-231']]]
LAST = [['transfer', ['12-09'], ['12-19'], [], [5, 6], ['T1'], ['3405'], ['ИОЗ-231']]]


class Reader:
    def __init__(self, *values):
        self.calls = 0
        self.answers = iter(values)

    def complete(self, prompt, facts, tokens):
        assert 'Иванова' not in str(facts)
        self.calls += 1
        value = next(self.answers)
        if isinstance(value, Exception):
            raise value
        return {'rows': copy.deepcopy(value)}


def lessons(*days):
    return [dict(id=day+t, group='ИОЗ-231', date=day, time=t, end=end, teacher='Доц. Иванов',
                 subject='История', kind='Лекция', room='3406')
            for day in days for t, end in [('15:40', '17:00'), ('17:10', '18:30')]]


class LiveTests(unittest.TestCase):
    def test_multiple_dates_atomic(self):
        rows = lessons('2026-03-04', '2026-04-29')
        proof = approvals([ORDERED], {}, Reader(PAIR, PAIR))
        self.assertTrue(proof)
        changed, notices, urls = apply_verified_changes(rows, [ORDERED], approvals=proof)
        self.assertFalse(notices)
        self.assertEqual(len(urls), 1)
        self.assertEqual([(r['date'], r['room']) for r in changed],
                         [('2026-03-07', '3205')]*2 + [('2026-05-02', '3604')]*2)
        for bad in (rows[:-1], rows + lessons('2026-05-02')):
            result, notices, urls = apply_verified_changes(bad, [ORDERED], approvals=proof)
            self.assertEqual(result, bad)
            self.assertTrue(notices)
            self.assertFalse(urls)

    def test_19719_order_without_explicit_binding_is_review_only(self):
        p = dict(ORDERED, text=ORDERED['text'].replace(' соответственно', '').replace('V-VI', 'III-IV'))
        ops = parse_post(p)['operations']
        self.assertEqual([(o['source_date'], o['destination_date'], o['rooms']) for o in ops],
                         [('2026-03-04', '2026-03-07', ['3205']), ('2026-04-29', '2026-05-02', ['3604'])])
        self.assertTrue(all(ORDER_REVIEW in o['flags'] for o in ops))
        self.assertFalse(approvals([p], {}, Reader()))
        self.assertFalse(approvals([dict(ORDERED, text=ORDERED['text'].replace(' соответственно', ''))], {}, Reader()))

    def test_relative_cache_and_revision(self):
        rows = lessons('2026-12-09')
        cache = {}
        proof = approvals([RELATIVE], cache, Reader(LAST, LAST))
        self.assertTrue(proof)
        self.assertEqual(approvals([RELATIVE], cache, Reader()), proof)
        got, notices, _ = apply_verified_changes(rows, [RELATIVE], approvals=proof)
        self.assertFalse(notices)
        self.assertEqual([x['date'] for x in got], ['2026-12-19']*2)
        for p in (dict(RELATIVE, edited=RELATIVE['date']+1),
                  dict(RELATIVE, text=RELATIVE['text'].replace('3405', '3406'))):
            self.assertEqual(apply_verified_changes(rows, [p], approvals=proof)[0], rows)
        self.assertEqual(apply_verified_changes(rows, [RELATIVE])[0], rows)

    @patch.dict('os.environ', {'CLOUD_RU_API_KEY': ''})
    def test_offline_disagreement_and_invalid_content(self):
        self.assertFalse(approvals([RELATIVE], {}))
        for value in ([], OSError(), ValueError(), PAIR, [['transfer']]):
            self.assertFalse(approvals([RELATIVE], {}, Reader(LAST, value)))
        for p in (dict(RELATIVE, attachments=[{}]), dict(RELATIVE, edited=RELATIVE['date']+86400),
                  dict(RELATIVE, text=RELATIVE['text'].replace('субботу', 'пятницу')),
                  dict(RELATIVE, text=RELATIVE['text'].replace('ИОЗ_231', 'ИОЗ_232')),
                  dict(RELATIVE, text=RELATIVE['text']+' Только для подгруппы 1.')):
            self.assertFalse(approvals([p], {}, Reader()))

    def test_import_replay_and_kill_switch(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from scripts import engine
        from scripts.import_plan import ExcelCheck
        with TemporaryDirectory() as d:
            root = Path(d)
            config = json.loads((engine.ROOT / 'semester.json').read_text())
            config['periods'] = [['2026-12-01', '2026-12-30']]
            (root / 'semester.json').write_text(json.dumps(config))
            data, docs = root / 'data', root / 'docs'
            rows = lessons('2026-12-09')
            data.mkdir()
            (data / 'base.json').write_text(json.dumps(dict(group='ИОЗ-231', semester=config, entries=rows)))
            def current():
                return json.loads((docs / 'schedule.json').read_text())
            with patch.multiple(engine, ROOT=root, DATA=data, DOCS=docs), \
                    patch.object(engine, 'read_excel', return_value=ExcelCheck(rows, True, None, [], [])), \
                    patch.object(engine, 'fetch_vk_posts', return_value=[RELATIVE]), \
                    patch.object(engine, 'load_excel_history', return_value=[]), \
                    patch.dict('os.environ', VK_HYBRID_LIVE='1', FORCE_SNAPSHOT='1',
                               CLOUD_RU_API_KEY='mock', VK_OBSERVATION_PATH=''), \
                    patch('scripts.vk_live.CloudReader', return_value=Reader(LAST, LAST)) as factory:
                engine.run()
                self.assertEqual(current()['entries'][0]['date'], '2026-12-19')
                self.assertEqual(len(current()['change_history']), 2)
                engine.run()
                self.assertEqual(current()['entries'][0]['date'], '2026-12-19')
                with patch.dict('os.environ', VK_HYBRID_LIVE='0'):
                    engine.run()
                self.assertEqual(current()['entries'], rows)
                self.assertTrue(current()['notices'])
                factory.assert_called_once()

    def test_limit_and_no_cache_on_transport_failure(self):
        sample = [dict(RELATIVE, id=i) for i in range(10, 15)]
        cache = {}
        reader = Reader(LAST, LAST, LAST, LAST)
        self.assertEqual(len(approvals(sample, cache, reader)), 2)
        self.assertEqual(reader.calls, 4)
        self.assertEqual(len(approvals(sample, cache, Reader(), allow_calls=False)), 2)
        failing = Reader(OSError())
        self.assertEqual(len(approvals(sample, cache, failing)), 2)
        self.assertEqual(failing.calls, 1)
        self.assertEqual(len(cache), 2)
