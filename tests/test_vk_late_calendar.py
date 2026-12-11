import json
import unittest
from datetime import datetime, date
from pathlib import Path
from scripts.group_context import GroupContext
from scripts.vk_production import apply_verified_changes

class LateCalendarTests(unittest.TestCase):
    def setUp(self):
        fixture = json.loads((Path(__file__).parent/'fixtures'/'vk_multigroup_real_20261211.json').read_text(encoding='utf-8'))
        self.cases = {case['group']:case for case in fixture['cases']}
        self.peer = fixture['peer']['entries']

    def replay(self, group, post_id, entries=None, stamp=None, post=None):
        case = self.cases[group]
        entries = case['entries'] if entries is None else entries
        post = post or next(p for p in case['posts'] if p['id']==post_id)
        context = GroupContext(group,{int(n):tuple(v) for n,v in case['pairs'].items()})
        periods = [tuple(map(date.fromisoformat,p)) for p in case['periods']]
        stamp = datetime.fromisoformat(case['imported_at']).timestamp() if stamp is None else stamp
        outcomes = {}
        rows, notices, links = apply_verified_changes(entries,[post],periods,
            excel_history=[(stamp,entries)], context=context, outcomes=outcomes,
            neighbor=self.peer if group=='ИОЗ-232' else [])
        return rows, notices, links, outcomes

    def test_explicit_old_slot_absent_new_slot_present(self):
        group = 'ИОЗ-232'
        rows, notices, links, outcomes = self.replay(group,20465)
        self.assertEqual(rows,self.cases[group]['entries'])
        self.assertFalse(notices)
        self.assertFalse(links)
        self.assertEqual(list(outcomes.values()),['confirmed'])

    def test_compound_transfer_and_cancellation_already_reflected(self):
        group = 'ИЯЗ-231'
        rows, notices, links, outcomes = self.replay(group,20382)
        self.assertEqual(rows,self.cases[group]['entries'])
        self.assertFalse(notices)
        self.assertFalse(links)
        self.assertEqual(list(outcomes.values()),['confirmed'])

    def test_retained_original_never_cancelled_on_late_snapshot_alone(self):
        for group, post_id in [('ИОЗ-232',20383),('ИОЗ-232',20384),('ИЯЗ-231',20383)]:
            with self.subTest(group=group,post_id=post_id):
                rows, notices, links, _ = self.replay(group,post_id)
                self.assertEqual(rows,self.cases[group]['entries'])
                self.assertEqual(len(notices),1)
                self.assertFalse(links)

    def test_wrong_room_and_missing_destination_remain_unresolved(self):
        group='ИЯЗ-231'
        original=self.cases[group]['entries']
        for entries in (
            [dict(r,room='9999') if r['date']=='2026-12-10' and r['time']=='18:40' else r for r in original],
            [r for r in original if not (r['date']=='2026-12-10' and r['time']=='20:10')],
        ):
            with self.subTest(entries=len(entries)):
                rows, notices, links, _ = self.replay(group,20382,entries=entries)
                self.assertEqual(rows,entries)
                self.assertEqual(len(notices),1)
                self.assertFalse(links)

    def test_old_snapshot_cannot_authorize_late_confirmation(self):
        group='ИОЗ-232'
        post=next(p for p in self.cases[group]['posts'] if p['id']==20465)
        rows, notices, links, _ = self.replay(group,20465,stamp=post['date']-1)
        self.assertEqual(rows,self.cases[group]['entries'])
        self.assertEqual(len(notices),1)
        self.assertFalse(links)
