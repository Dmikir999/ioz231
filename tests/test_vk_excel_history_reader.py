import json
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import engine
from scripts.vk_excel_history import load_excel_history
from tests.test_vk_production import row


class HistoryReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / '.git').mkdir()
        self.config = json.loads((engine.ROOT / 'semester.json').read_text())
        self.periods = [tuple(map(date.fromisoformat, pair)) for pair in self.config['periods']]
        self.now = datetime(2026, 11, 27, tzinfo=timezone.utc)

    def snapshot(self, hours, room='3205'):
        lesson = dict(row('2026-11-27', '18:40', 'a'), source='base', room=room)
        return dict(group=engine.GROUP, semester=self.config, source=self.config['source'],
                    entries=[lesson], sha256=room, imported_at=(self.now+timedelta(hours=hours)).isoformat())

    def read(self, current, history):
        calls = [('h'+str(i)) for i in range(len(history))]
        def batch(records):
            response = bytearray()
            for record in records:
                content = json.dumps(record).encode()
                response.extend(b'object blob %d\n' % len(content) + content + b'\n')
            return bytes(response)
        replies = ['\n'.join(calls).encode(), *(batch(history[i:i+8]) for i in range(0,len(history),8))]
        with patch('scripts.vk_excel_history.subprocess.check_output', side_effect=replies):
            return load_excel_history(self.root, current, self.periods)

    def test_batch_boundary_keeps_order_and_stops_at_missing_blob(self):
        history = [self.snapshot(-i) for i in range(10)]
        self.assertEqual(len(self.read(history[0], history)), 10)
        previous = json.dumps(history[1]).encode()
        response = b'object blob %d\n' % len(previous) + previous + b'\nh2:data/base.json missing\n'
        with patch('scripts.vk_excel_history.subprocess.check_output', side_effect=[b'h1\nh2', response]):
            actual = load_excel_history(self.root, history[0], self.periods)
        self.assertEqual(len(actual), 2)
        self.assertLess(actual[0][0], actual[1][0])

    def test_old_timestamp_collision_preserves_newer_proof(self):
        current = self.snapshot(1)
        history = [current, self.snapshot(0), self.snapshot(-4), self.snapshot(-4, '3501'), self.snapshot(-5)]
        self.assertEqual([stamp for stamp, _ in self.read(current, history)],
                         [self.now.timestamp(), self.now.timestamp()+3600])

    def test_heartbeat_is_bound_to_the_exact_preceding_snapshot(self):
        current, old = self.snapshot(1), self.snapshot(-72, '3401')
        check = dict(sha256=old['sha256'], imported_at=old['imported_at'], checked_at=self.now.isoformat())
        current['previous_excel_check'] = check
        observed = self.read(current, [current, old])
        self.assertEqual([rows[0]['room'] for _, rows in observed], ['3401', '3401', '3205'])
        self.assertEqual(observed[1][0], self.now.timestamp())
        check['sha256'] = 'another-file'
        self.assertEqual(len(self.read(current, [current, old])), 2)

    def test_broken_state_or_other_semester_stops_chain(self):
        current = self.snapshot(1)
        for bad in (dict(self.snapshot(-1), semester={}), dict(self.snapshot(-1), warnings=['partial']),
                    dict(self.snapshot(-1), imported_at='2026-11-26'), dict(self.snapshot(-1), entries=[])):
            self.assertEqual(len(self.read(current, [bad, self.snapshot(-5)])), 1)

    def test_normal_offline_update_recovers_a_transfer_without_prior_publication(self):
        data, docs = self.root/'data', self.root/'docs'
        data.mkdir()
        docs.mkdir()
        for name in ('base.json','posts.json'):
            (data/name).write_bytes((engine.DATA/name).read_bytes())
        (self.root/'semester.json').write_text(json.dumps(self.config))
        current = json.loads((data/'base.json').read_text())
        post = next(p for p in json.loads((data/'posts.json').read_text())['items'] if p['id'] == 20465)
        old = dict(current, entries=[dict(r, date='2026-12-11') if
                   r['date']=='2026-11-27' and 'Нидерман' in r['teacher'] and r['time']=='20:10'
                   else r for r in current['entries']])
        timeline = [(post['date']-60, old['entries']), (post['date']+60, current['entries'])]
        with patch.multiple(engine, ROOT=self.root, DATA=data, DOCS=docs), \
                patch.object(engine,'load_excel_history',return_value=timeline) as reader, \
                patch.object(engine,'fetch_vk_posts',side_effect=OSError), \
                patch.object(engine,'fetch_mail_xlsx',side_effect=OSError):
            engine.run()
        reader.assert_called_once()
        published = json.loads((docs/'schedule.json').read_text())
        self.assertIn('https://vk.com/wall-70091881_20465', published['applied_change_links'])
