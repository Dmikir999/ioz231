import unittest
from datetime import date,datetime
from scripts.domain import TZ
from scripts.vk_source import OWNER,sync_history,active_posts,post_url,retained_links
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

    def test_applied_bulletin_edited_to_attachment(self):
        now=datetime(2026,11,29,tzinfo=TZ)
        periods=[(date(2026,9,1),date(2026,12,31))]
        original=dict(id=1,owner_id=OWNER,date=int(now.timestamp()),text='#ИОЗ_231 — VII пара отменена.')
        edited=dict(original,text='',attachments=[{'type':'photo'}])
        history,warnings=sync_history([original],[edited],lambda ids:[],periods,applied_links=[post_url(original)])
        self.assertEqual(retained_links(history,periods),{post_url(original)})
        self.assertEqual(active_posts(history,periods)[0]['text'],original['text'])
        self.assertIn('вложение',warnings[0])
        history,_=sync_history(history,[edited],lambda ids:[],periods)
        self.assertEqual(retained_links(history,periods),{post_url(original)})
        history,_=sync_history(history,[original],lambda ids:[],periods)
        self.assertEqual(retained_links(history,periods),set())
        self.assertEqual(active_posts(history,periods)[0]['text'],original['text'])

    def test_duplicate_source_records_fail_closed(self):
        now=datetime(2026,11,29,tzinfo=TZ)
        periods=[(date(2026,9,1),date(2026,12,31))]
        post=dict(id=1,owner_id=OWNER,date=int(now.timestamp()),text='#ИОЗ_231')
        with self.assertRaises(ValueError):
            sync_history([], [post,dict(post,text='different')],lambda ids:[],periods)
        with self.assertRaises(ValueError):
            sync_history([post],[],lambda ids:[post,dict(post,text='different')],periods)
