import unittest
from datetime import datetime, timedelta, timezone
from scripts.publication import should_publish
from scripts.compare_published import matches


class PublicationPolicyTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,11,29,1,0,tzinfo=timezone.utc)
        self.old={'checked_at':(self.now-timedelta(minutes=3, seconds=59)).isoformat(),
                  'sources_checked_at':(self.now-timedelta(minutes=3, seconds=59)).isoformat(),
                  'source_live':True,'vk_ok':True,'entries':[{'id':'one'}],'warnings':[]}
        self.new={**self.old,'checked_at':self.now.isoformat(),'sources_checked_at':self.now.isoformat()}

    def test_timestamp_only_deferred(self):
        self.assertFalse(should_publish(self.old,self.new,self.now))

    def test_heartbeat_and_force(self):
        old={**self.old,'checked_at':(self.now-timedelta(minutes=4)).isoformat()}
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

    def test_public_verification_fails_closed_and_recovers(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from scripts import compare_published as verifier
        index='<meta name="app-build" content="1234567890abcdef">'
        with tempfile.TemporaryDirectory() as directory:
            site=Path(directory)
            (site/'index.html').write_text(index)
            (site/'schedule.json').write_text('{"a":1}')
            with patch.object(verifier,'SITE',site):
                with patch.object(verifier,'fetch',side_effect=OSError('offline')):
                    self.assertEqual(verifier.main(),1)
                with patch.object(verifier,'fetch',side_effect=[index.encode(),b'{"a":2}']):
                    self.assertEqual(verifier.main(),1)
                with patch.object(verifier,'fetch',side_effect=[index.encode(),b'invalid']):
                    self.assertEqual(verifier.main(),1)
                # A matching main schedule is not sufficient after group selection.
                with patch.object(verifier,'fetch',side_effect=[index.encode(),b'{"a":1}']):
                    self.assertEqual(verifier.main(),1)
                (site/'schedules').mkdir()
                (site/'schedules'/'ioz232.json').write_text('{"group":"ИОЗ-232"}')
                (site/'schedules'/'iyaz231.json').write_text('{"group":"ИЯЗ-231"}')
                other=[(site/'schedules'/name).read_bytes() for name in ('ioz232.json','iyaz231.json')]
                with patch.object(verifier,'fetch',side_effect=[index.encode(),b'{"a":1}',other[0],b'{}']):
                    self.assertEqual(verifier.main(),1)
                with patch.object(verifier,'fetch',side_effect=[index.encode(),b'{"a":1}',*other]):
                    self.assertEqual(verifier.main(),0)
