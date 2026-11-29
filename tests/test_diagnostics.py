import unittest
from datetime import datetime,timedelta,timezone
from scripts.diagnostics import freshness,diagnostics

class DiagnosticsTests(unittest.TestCase):
    def test_boundaries(self):
        now=datetime(2026,11,29,tzinfo=timezone.utc)
        for seconds,expected in [(0,'fresh'),(1799,'fresh'),(1800,'warning'),(3599,'warning'),(3600,'critical'),(-1,'unknown')]:
            self.assertEqual(freshness((now-timedelta(seconds=seconds)).isoformat(),now),expected)
        for stamp in (None,'bad','2026-11-29'):
            self.assertEqual(freshness(stamp,now),'unknown')
    def test_review_is_not_transport_failure(self):
        now=datetime(2026,11,29,tzinfo=timezone.utc)
        result=diagnostics({'vk_ok':True,'vk_checked_at':now.isoformat(),'notices':[{}],'applied_change_links':['a','a']},now)
        self.assertTrue(result['vk_verified'])
        self.assertEqual(result['review_count'],1)
        self.assertEqual(result['applied_count'],1)
        self.assertEqual(result['excel_freshness'],'unknown')
