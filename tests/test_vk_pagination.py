import unittest
from unittest.mock import patch
from scripts.vk_source import OWNER, fetch_vk_posts


class PaginationTests(unittest.TestCase):
    def setUp(self):
        self.rows=[dict(id=i, owner_id=OWNER, date=i+1000, text='', attachments=[])
                   for i in range(250,0,-1)]

    def wall(self, method, params):
        self.assertEqual(method,'wall.get')
        offset=params.get('offset',0)
        return {'count':len(self.rows),'items':self.rows[offset:offset+100]}

    def test_recovers_more_than_one_page_without_duplicates(self):
        with patch('scripts.vk_source.request',side_effect=self.wall):
            result=fetch_vk_posts(since=1000)
        self.assertEqual(result,self.rows)

    def test_limit_fails_closed(self):
        with patch('scripts.vk_source.request',side_effect=self.wall):
            with self.assertRaises(RuntimeError):
                fetch_vk_posts(since=1000,max_pages=1)

    def test_gap_fails_closed(self):
        def broken(method,params):
            result=self.wall(method,params)
            if params.get('offset')==90:
                result['items']=self.rows[91:191]
            return result
        with patch('scripts.vk_source.request',side_effect=broken):
            with self.assertRaises(RuntimeError):
                fetch_vk_posts(since=1000)

    def test_short_page_fails_closed(self):
        with patch('scripts.vk_source.request',return_value={'count':250,'items':self.rows[:99]}):
            with self.assertRaises(RuntimeError):
                fetch_vk_posts(since=1000)

    def test_changed_head_fails_closed(self):
        calls=0
        def changed(method,params):
            nonlocal calls
            result=self.wall(method,params)
            if not params.get('offset'):
                calls+=1
                if calls>1:
                    result['items']=[{**result['items'][0],'text':'edited'}]+result['items'][1:]
            return result
        with patch('scripts.vk_source.request',side_effect=changed):
            with self.assertRaises(RuntimeError):
                fetch_vk_posts(since=1000)

    def test_head_engagement_counts_do_not_abort_consistent_history(self):
        calls=0
        def changing_counters(method,params):
            nonlocal calls
            calls+=1
            reply=self.wall(method,params)
            reply['items']=[{**p,'views':{'count':calls},'likes':{'count':calls}} for p in reply['items']]
            return reply
        with patch('scripts.vk_source.request',side_effect=changing_counters):
            result=fetch_vk_posts(since=1000)
        self.assertEqual([p['id'] for p in result],[p['id'] for p in self.rows])

    def test_official_history_restarts_if_overlap_text_is_edited(self):
        from scripts.vk_source import fetch_vk_history
        calls=[]
        edited=False
        def changing_overlap(method,params):
            nonlocal edited
            offset=params.get('offset',0)
            calls.append(offset)
            if offset==90 and not edited:
                self.rows[93]=dict(self.rows[93],text='Исправленный текст',edited=1500)
                edited=True
            return self.wall(method,params)
        with patch('scripts.vk_source.request',side_effect=changing_overlap), patch('scripts.vk_source.time.sleep') as wait:
            result=fetch_vk_history(since=1000)
        self.assertEqual(calls[:4],[0,90,0,90])
        self.assertEqual(result[93]['text'],'Исправленный текст')
        wait.assert_called_once_with(1)

    def test_official_history_never_retries_unverified_source_identity(self):
        from scripts.vk_source import fetch_vk_history
        reply={'count':1,'items':[dict(self.rows[0],owner_id=123)]}
        with patch('scripts.vk_source.request',return_value=reply) as request, patch('scripts.vk_source.time.sleep') as wait:
            with self.assertRaises(ValueError):
                fetch_vk_history(since=1000)
        request.assert_called_once()
        wait.assert_not_called()
