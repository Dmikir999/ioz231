"""One conservative recovery run per stale public schedule."""
from datetime import datetime, timedelta, timezone
from subprocess import TimeoutExpired
from unittest import TestCase
from unittest.mock import patch

from scripts import schedule_watchdog as watchdog


class ScheduleWatchdogTests(TestCase):
    now=datetime(2026,12,4,12,0,tzinfo=timezone.utc)

    def at(self,minutes):
        return (self.now-timedelta(minutes=minutes)).isoformat()

    def schedule(self,full,checked=None,excel=True,vk=True):
        return dict(group='ИОЗ-231',status='ok',entries=[{'id':'one'}],sources_checked_at=self.at(full),
                    checked_at=self.at(full if checked is None else checked),source_live=excel,vk_ok=vk)

    def run_info(self,age,status='completed',conclusion='success',event='schedule',title='Update'):
        return dict(head_branch='main',status=status,conclusion=conclusion,event=event,
                    display_title=title,created_at=self.at(age))

    def decide(self,public,committed,runs=(),recoveries=()):
        return watchdog.evaluate(public,committed,list(runs),list(recoveries),self.now)

    def test_fresh_public_site_does_not_need_github_api(self):
        self.assertEqual(watchdog.evaluate(self.schedule(10),None,None,None,self.now)['state'],'fresh')

    def test_recover_after_three_missing_five_minute_checks(self):
        self.assertEqual(self.decide(self.schedule(14),self.schedule(14))['state'],'fresh')
        old=self.schedule(15)
        self.assertTrue(self.decide(old,old)['dispatch'])
        self.assertFalse(self.decide(old,old,[self.run_info(9)])['dispatch'])
        self.assertTrue(self.decide(old,old,[self.run_info(10)])['dispatch'])

    def test_distinguishes_pages_lag_source_failure_and_delayed_import(self):
        old=self.schedule(90)
        cases=[
            (self.schedule(5),[],'pages_behind',True),
            (self.schedule(90,checked=5,vk=False),[self.run_info(6)],'source_unavailable',False),
            (old,[self.run_info(75)],'import_overdue',True),
            (old,[self.run_info(6,conclusion='failure')],'import_failed',True),
            (old,[self.run_info(6)],'recent_import',False),
        ]
        for main,runs,state,dispatch in cases:
            with self.subTest(state=state):
                out=self.decide(old,main,runs)
                self.assertEqual((out['state'],out['dispatch']),(state,dispatch))

    def test_active_update_suppresses_recovery_even_when_site_is_behind(self):
        for status in watchdog.ACTIVE:
            result=self.decide(self.schedule(90),self.schedule(10),[self.run_info(80,status=status)])
            self.assertEqual(result['state'],'already_running')
            self.assertFalse(result['dispatch'])

    def test_one_recovery_per_public_snapshot_not_forever(self):
        old=self.schedule(135)
        first=self.decide(old,self.schedule(90))
        previous=self.run_info(90,event='workflow_dispatch',title=watchdog.RECOVERY_TAG+first['incident'])
        self.assertEqual(self.decide(old,self.schedule(90),recoveries=[previous])['state'],'recovery_already_requested')
        self.assertTrue(self.decide(self.schedule(70),self.schedule(70),recoveries=[previous])['dispatch'])

    def test_invalid_snapshots_and_unknown_run_state_fail_closed(self):
        old=self.schedule(90)
        self.assertEqual(self.decide(None,old)['state'],'public_unavailable')
        self.assertEqual(self.decide(old,self.schedule(120))['state'],'unverified')
        self.assertEqual(self.decide(old,old,[self.run_info(10,status='mystery')])['state'],'unverified')
        self.assertEqual(self.decide(self.schedule(-1),old)['state'],'public_unavailable')

    def test_rechecks_evidence_and_never_resends_uncertain_dispatch(self):
        pending={'state':'import_overdue','dispatch':True,'incident':'one'}
        active={'state':'already_running','dispatch':False}
        with patch.object(watchdog,'inspect',side_effect=[pending,active]), patch('scripts.schedule_watchdog.subprocess.run') as cmd:
            self.assertEqual(watchdog.run(allow_dispatch=True)['state'],'already_running')
            cmd.assert_not_called()
        with patch.object(watchdog,'inspect',return_value=pending), patch('scripts.schedule_watchdog.subprocess.run',side_effect=TimeoutExpired('gh',20)) as cmd:
            self.assertEqual(watchdog.run(allow_dispatch=True)['state'],'request_unconfirmed')
            cmd.assert_called_once()

    def test_manual_check_never_dispatches_and_automatic_dispatch_is_bound_to_main(self):
        selected={'state':'pages_behind','dispatch':True,'incident':'1234567890abcdef'}
        with patch.object(watchdog,'inspect',return_value=selected), patch('scripts.schedule_watchdog.subprocess.run') as cmd:
            watchdog.run(allow_dispatch=False)
            cmd.assert_not_called()
            self.assertEqual(watchdog.run(allow_dispatch=True)['state'],'recovery_requested')
            args=cmd.call_args.args[0]
            self.assertEqual(args[:4],['gh','workflow','run','update.yml'])
            self.assertEqual(args[4:8],['--repo','Dmikir999/ioz231','--ref','main'])
            self.assertEqual(args[-1],'recovery_id=1234567890abcdef')

    def test_incomplete_recovery_history_will_not_authorize_another_run(self):
        incomplete='{"total_count":101,"workflow_runs":'+str([{}]*100)+'}'
        with patch('scripts.schedule_watchdog.subprocess.check_output',return_value=incomplete):
            with self.assertRaises(ValueError):
                watchdog.list_runs(full=self.now)
