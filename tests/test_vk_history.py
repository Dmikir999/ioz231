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
