import unittest
from datetime import datetime, timedelta, timezone
from scripts.publication import should_publish
from scripts.compare_published import matches


class PublicationPolicyTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,11,29,1,0,tzinfo=timezone.utc)
        self.old={'checked_at':(self.now-timedelta(minutes=14)).isoformat(),
                  'sources_checked_at':(self.now-timedelta(minutes=14)).isoformat(),
                  'source_live':True,'vk_ok':True,'entries':[{'id':'one'}],'warnings':[]}
        self.new={**self.old,'checked_at':self.now.isoformat(),'sources_checked_at':self.now.isoformat()}

    def test_timestamp_only_deferred(self):
        self.assertFalse(should_publish(self.old,self.new,self.now))

    def test_heartbeat_and_force(self):
        old={**self.old,'checked_at':(self.now-timedelta(minutes=15)).isoformat()}
        self.assertTrue(should_publish(old,self.new,self.now))
        self.assertTrue(should_publish(self.old,self.new,self.now,force=True))

    def test_real_changes_immediate(self):
        for change in ({'vk_ok':False},{'source_live':False},{'entries':[{'id':'two'}]},{'warnings':['review']}):
            with self.subTest(change=change):
                self.assertTrue(should_publish(self.old,{**self.new,**change},self.now))

    def test_missing_or_invalid_stamp(self):
        for stamp in ('bad',None,(self.now+timedelta(hours=1)).isoformat()):
            self.assertTrue(should_publish({**self.old,'checked_at':stamp},self.new,self.now))

    def test_skip_deploy_requires_matching_data_and_build(self):
        index='<meta name="app-build" content="1234567890abcdef">'
        self.assertTrue(matches(index,'{"a":1}',index,'{ "a": 1 }'))
        self.assertFalse(matches(index,'{"a":1}',index,'{"a":2}'))
        self.assertFalse(matches(index,'{"a":1}',index.replace('1234','4321'),'{"a":1}'))
        self.assertFalse(matches(index,'{"a":1}','no build','{"a":1}'))
