import unittest
from datetime import date, datetime
from scripts.domain import TZ
from scripts.vk_source import OWNER, sync_history, active_posts
from scripts.vk_reconcile import reconcile

class AttachmentReviewTests(unittest.TestCase):
    def test_unscoped_external_content(self):
        periods=[(date(2026,9,1),date(2026,12,31))]
        stamp=int(datetime(2026,11,29,tzinfo=TZ).timestamp())
        for external in ({'attachments':[{'type':'photo'}]},
                         {'attachments':[{'type':'doc'}]},
                         {'copy_history':[{'text':'forwarded'}]}):
            with self.subTest(external=external):
                post=dict(id=1,owner_id=OWNER,date=stamp,text='',**external)
                history,warnings=sync_history([], [post], lambda ids:[], periods)
                self.assertEqual(history[0]['state'],'attachment_review')
                self.assertTrue(warnings)
                self.assertEqual(active_posts(history,periods),[])
    def test_forwarded_target_is_not_applied(self):
        post=dict(id=1,owner_id=OWNER,date=1795900000,
                  text='#ИОЗ_231 — VII пара отменена.',copy_history=True)
        rows,report=reconcile([],post)
        self.assertEqual(rows,[])
        self.assertEqual(report['status'],'review')
