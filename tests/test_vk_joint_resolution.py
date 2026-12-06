import json
from pathlib import Path
import unittest

from scripts.vk_language import parse_post
from scripts.vk_production import apply_verified_changes
from scripts.vk_reconcile import assign_shared_transfers
from tests.test_vk_production import row
from tests.test_vk_reconcile import post


class JointResolutionTests(unittest.TestCase):
    def setUp(self):
        baseline = json.loads(Path(__file__).with_name('vk_production_baseline.json').read_text())
        self.post = next(p for p in baseline['posts'] if p['id'] == 20384)
        self.ours = [e for e in baseline['entries'] if e['date'] == '2026-11-03' and e['kind'] == 'Практика']
        self.peer = [dict(e, group='ИОЗ-232', time=t) for e, t in zip(self.ours, ('20:10', '18:40'))]
        self.blocker = dict(self.peer[0], id='occupied', teacher='Другой преподаватель',
                            date='2026-11-09', time='18:40')

    def test_partial_excel_resolves_rotation_in_both_clause_orders(self):
        ops = parse_post(self.post)['operations']
        # The peer cannot move either teacher into a slot occupied by an unrelated class.
        # A positive peer destination for the other teacher disambiguates both practices.
        witness = dict(self.peer[1], date='2026-11-09', id='peer-lesson')
        for operations in (ops, list(reversed(ops))):
            found = assign_shared_transfers(self.ours, [*self.peer, witness], operations)
            self.assertEqual({o['teachers'][0]: o['destination_pairs'] for o in found},
                             {'Челноковой': [7], 'Черненькой': [8]})
        updated, reviews, links = apply_verified_changes(self.ours, [self.post], neighbor=[*self.peer, witness])
        self.assertEqual(len(links), 1)
        self.assertFalse(reviews)
        self.assertEqual([(r['date'], r['time'], r['room']) for r in updated],
                         [('2026-11-09', '18:40', '3509'), ('2026-11-09', '20:10', '3506')])
        self.assertEqual({r['group'] for r in updated}, {'ИОЗ-231'})

    def test_both_groups_excel_catches_up_to_a_previously_published_move(self):
        witness = dict(self.peer[1], date='2026-11-09', id='witness')
        prior, _, links = apply_verified_changes(self.ours, [self.post], neighbor=[*self.peer, witness])
        ours = [dict(e, date='2026-11-09', id='new'+e['id']) for e in self.ours]
        peer = [dict(e, date='2026-11-09') for e in self.peer]
        rows, reviews, applied = apply_verified_changes(ours, [self.post], previous_schedule=prior, neighbor=peer)
        self.assertEqual(applied, links)
        self.assertFalse(reviews)
        self.assertTrue(all(r['previous_date'] == '2026-11-03' for r in rows))
        self.assertFalse(apply_verified_changes(ours, [self.post], neighbor=peer)[2])

    def test_ambiguous_conflicting_or_missing_peer_stays_on_review(self):
        for peer in ([], self.peer, self.peer[:1], self.peer + [self.blocker],
                     [dict(e, time=o['time']) for e, o in zip(self.peer, self.ours)]):
            entries, reviews, links = apply_verified_changes(self.ours, [self.post], neighbor=peer)
            self.assertFalse(links)
            self.assertTrue(reviews)
            self.assertEqual(entries, self.ours)

    def test_joint_matching_cannot_prove_preexisting_destination_was_created_by_post(self):
        ours = self.ours + [dict(e, date='2026-11-09', id='new'+e['id']) for e in self.ours]
        peer = self.peer + [dict(e, date='2026-11-09') for e in self.peer]
        entries, reviews, links = apply_verified_changes(ours, [self.post], neighbor=peer)
        self.assertFalse(links)
        self.assertTrue(reviews)
        self.assertIn('09.11 в 18:40, ауд. 3509', reviews[0]['reason'])
        self.assertIn('09.11 в 20:10, ауд. 3506', reviews[0]['reason'])
        self.assertFalse(any(e.get('changed') for e in entries))

    def test_mixed_whole_group_and_dotted_subgroup_is_atomic(self):
        item = post('#ИОЗ_231 — VIII пара 11.12 отменена.\n#ИОЗ_231.2 — VII пара 27.11 отменена.')
        original = [row('2026-12-11', '20:10', 'a')]
        rows, reviews, links = apply_verified_changes(original, [item])
        self.assertEqual(rows, original)
        self.assertTrue(reviews)
        self.assertFalse(links)

    def test_missing_source_time_survives_later_imports_with_evidence(self):
        item = post('#ИОЗ_231 — занятие доц. Нидерман перенесено с пятницы 11.12 на пятницу 27.11, VII пара.')
        stamp = item['date']
        before = [row('2026-12-11', '20:10', 'a')]
        after = [row('2026-11-27', '18:40', 'b')]
        timeline = [(stamp - 60, before), (stamp + 60, after), (stamp + 90000, after)]
        published, reviews, links = apply_verified_changes(after, [item], previous_base=after, excel_history=timeline)
        self.assertFalse(reviews)
        self.assertEqual(len(links), 1)
        self.assertEqual(published[0]['previous_time'], '20:10')
        self.assertEqual(apply_verified_changes(after, [item], previous_schedule=published), (published, [], links))
        disputed = [(stamp - 60, before + after), (stamp + 60, after)]
        self.assertFalse(apply_verified_changes(after, [item], previous_base=after, excel_history=disputed)[2])
