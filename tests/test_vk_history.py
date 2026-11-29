import unittest
from datetime import date, datetime
from scripts.domain import TZ
from scripts.vk_source import OWNER, sync_history, active_posts

PERIODS=[(date(2026,9,1),date(2026,12,30))]
STAMP=int(datetime(2026,11,28,tzinfo=TZ).timestamp())
POST=dict(id=123,owner_id=OWNER,date=STAMP,text='#ИОЗ_231 — занятие 28.11',attachments=[])


class HistoryTests(unittest.TestCase):
    def test_edited_scope_removed(self):
        history,warnings=sync_history([POST],[{**POST,'text':'#ИОЗ_232'}],lambda _:[],PERIODS)
        self.assertEqual(active_posts(history,PERIODS),[])
        self.assertEqual(history[0]['state'],'irrelevant')

    def test_missing_is_reversible_and_warned(self):
        history,warnings=sync_history([POST],[],lambda _:[],PERIODS)
        self.assertEqual(active_posts(history,PERIODS),[])
        self.assertTrue(warnings)
        restored,warnings=sync_history(history,[],lambda _:[POST],PERIODS)
        self.assertEqual(len(active_posts(restored,PERIODS)),1)
        self.assertFalse(warnings)

    def test_missing_previously_applied_is_retained(self):
        url=f'https://vk.com/wall{OWNER}_{POST["id"]}'
        history,warnings=sync_history([POST],[],lambda _:[],PERIODS,applied_links=[url])
        self.assertTrue(warnings)
        self.assertEqual(history[0]['state'],'unavailable')
        self.assertEqual(history[0]['unavailable_reason'],'missing')
        self.assertEqual(len(active_posts(history,PERIODS)),1)
        again,_=sync_history(history,[],lambda _:[],PERIODS)
        self.assertEqual(len(active_posts(again,PERIODS)),1)
        restored,warnings=sync_history(again,[],lambda _:[POST],PERIODS)
        self.assertFalse(warnings)
        self.assertNotIn('retain_applied',restored[0])

    def test_deleted_is_not_a_confirmed_cancellation(self):
        url=f'https://vk.com/wall{OWNER}_{POST["id"]}'
        tombstone=dict(id=POST['id'],owner_id=OWNER,is_deleted=True)
        history,warnings=sync_history([POST],[],lambda _:[tombstone],PERIODS,applied_links=[url])
        self.assertEqual(history[0]['unavailable_reason'],'deleted')
        self.assertEqual(len(active_posts(history,PERIODS)),1)
        self.assertTrue(warnings)

    def test_failed_lookup_does_not_mutate_prior(self):
        def fail(_):raise RuntimeError('network')
        with self.assertRaises(RuntimeError):
            sync_history([POST],[],fail,PERIODS)
        self.assertEqual(active_posts([POST],PERIODS),[POST])

    def test_wrong_owner_rejected(self):
        with self.assertRaises(ValueError):
            sync_history([],[{**POST,'owner_id':-1}],lambda _:[],PERIODS)

    def test_outside_semester_not_applied(self):
        self.assertFalse(active_posts([POST],[(date(2027,2,1),date(2027,6,30))]))

    def test_cross_year_post_in_semester(self):
        p={**POST,'date':int(datetime(2026,12,20,tzinfo=TZ).timestamp()),
           'text':'#ИОЗ_231 — занятие 12.01'}
        self.assertEqual(active_posts([p],[(date(2027,1,25),date(2027,6,30))]),[])
        self.assertEqual(active_posts([p],[(date(2027,2,1),date(2027,6,30))]),[])
        p['date']=int(datetime(2026,11,29,tzinfo=TZ).timestamp())
        self.assertEqual(active_posts([p],[(date(2027,1,10),date(2027,6,30))]),[p])
