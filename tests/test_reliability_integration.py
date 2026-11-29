import unittest
from datetime import date,datetime
from scripts.domain import TZ
from scripts.vk_source import OWNER,sync_history,active_posts
from scripts.vk_registry import build_registry
from scripts.diagnostics import diagnostics

class ReliabilityIntegrationTests(unittest.TestCase):
    def test_attachment_review_end_to_end(self):
        now=datetime(2026,11,29,tzinfo=TZ)
        periods=[(date(2026,9,1),date(2026,12,31))]
        post=dict(id=1,owner_id=OWNER,date=int(now.timestamp()),text='',attachments=[{'type':'photo'}])
        history,warnings=sync_history([], [post],lambda ids:[],periods)
        self.assertEqual(active_posts(history,periods),[])
        registry=build_registry(history,periods,[],[],[],{})
        self.assertEqual(registry[0]['status'],'review')
        self.assertTrue(registry[0]['reason'])
        result=diagnostics({'change_registry':registry,'warnings':warnings,'vk_ok':True},now)
        self.assertEqual(result['review_count'],1)
        self.assertTrue(result['vk_verified'])
