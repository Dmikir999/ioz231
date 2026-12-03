import unittest
from datetime import datetime, timedelta, timezone
from scripts.vk_gap_watch import compare


class GapWatchTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 4, 9, tzinfo=timezone.utc)
        self.old = int((self.now - timedelta(hours=2)).timestamp())
        self.snapshot = dict(group='ИОЗ-231', vk_ok=True, vk_checked_at=self.now.isoformat(),
                             change_registry=[])

    def post(self, i, text='Для ИОЗ‑231 пара отменена.', **fields):
        return dict(id=i, owner_id=-70091881, date=self.old, text=text) | fields

    def test_detects_misses_and_reviews_without_reporting_applied(self):
        self.snapshot['change_registry'] = [
            dict(post_id=2, status='review', reason='две пары'),
            dict(post_id=3, status='applied', edited_at=self.old),
            dict(post_id=4, status='applied', edited_at=self.old),
        ]
        rows = compare([
            self.post(1), self.post(2), self.post(3),
            self.post(4, edited=self.old+1), self.post(5, 'Для ИОЗ-232 пара отменена.'),
            self.post(6, 'ИОЗ-231, ссылка на общий диск.'),
            self.post(7, date=int(self.now.timestamp())-10),
            self.post(8, 'Для ИОЗ-231а пара отменена.'),
        ], self.snapshot, self.now)
        self.assertEqual([(r['post_id'], r['status']) for r in rows],
                         [(1, 'not_seen'), (2, 'review'), (4, 'not_seen')])

    def test_outage_and_lag_are_not_mislabeled_as_misses(self):
        for fields in [dict(vk_ok=False), dict(vk_checked_at=None),
                       dict(vk_checked_at=(self.now-timedelta(hours=3)).isoformat())]:
            with self.subTest(fields=fields):
                row, = compare([self.post(1)], self.snapshot | fields, self.now)
                self.assertEqual(row['status'], 'source_not_verified')
