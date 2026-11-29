import unittest
from datetime import date, datetime
from scripts.domain import TZ
from scripts.vk_source import OWNER, post_url
from scripts.vk_registry import build_registry


class RegistryTests(unittest.TestCase):
    def test_outcomes(self):
        periods=[(date(2026,9,1),date(2026,12,30))]
        stamp=int(datetime(2026,11,28,tzinfo=TZ).timestamp())
        posts=[dict(id=i,owner_id=OWNER,date=stamp,text='') for i in range(1,7)]
        posts[0].update(state='unavailable',retain_applied=True)
        posts[3].update(state='irrelevant')
        posts[4].update(state='unavailable',unavailable_reason='missing')
        urls=[post_url(p) for p in posts]
        rows=build_registry(posts,periods,[urls[0]],
            [{'url':urls[1],'reason':'ambiguous'},{'url':urls[2],'reason':'exception'}],
            [{'url':urls[0],'lesson_id':'b'},{'url':urls[0],'lesson_id':'a'}],
            {urls[2]:'error'})
        self.assertEqual([r['status'] for r in rows],
                         ['applied','review','error','irrelevant','unavailable','unclassified'])
        self.assertEqual(rows[0]['lesson_ids'],['a','b'])
        self.assertTrue(rows[0]['retained'])
        self.assertEqual(rows[1]['reason'],'ambiguous')
        self.assertEqual(rows[4]['reason'],'missing')
