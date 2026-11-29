import unittest

from scripts.vk_language import parse_post
from scripts.vk_production import apply_verified_changes
from tests.test_vk_production import row
from tests.test_vk_reconcile import post


class GroupAssignmentTests(unittest.TestCase):
    def test_distinct_pair_ranges_in_real_bulletin_19962(self):
        bulletin = post('#ИОЗ_231, #ИОЗ_232 — занятия у 4-й подгруппы ст.пр. Пыхтиной '
                        'перенесены с субботы 16.05 на субботу 23.05 - I-II пары, ауд. 3407.\n\n'
                        'Занятия доц. Звонаревой перенесены с пятницу 15.05 на вторник 19.05 - '
                        'I-II пары с группой ИОЗ-232, III-IV пары с группой ИОЗ-231, ауд. 3304.')
        bulletin['date'] = 1777379570
        parsed = parse_post(bulletin)
        self.assertFalse(parsed['unparsed'])
        subgroup, first, second = parsed['operations']
        self.assertEqual(subgroup['subgroup'], 'подгруппа 4')
        self.assertEqual((first['groups'], first['destination_pairs']), (['ИОЗ-232'], [1, 2]))
        self.assertEqual((second['groups'], second['destination_pairs'], second['rooms']),
                         (['ИОЗ-231'], [3, 4], ['3304']))

    prefix = ('#ИОЗ_231, #ИОЗ_232 — лекция доц. Нидерман перенесена '
              'с VIII пары 11.12 на пятницу 27.11 — ')

    def test_production_moves_only_the_named_groups_slot(self):
        message = post(self.prefix + 'VII пара с группой ИОЗ-232, VI пара с группой ИОЗ-231, ауд. 3304.')
        entries, notices, links = apply_verified_changes([row('2026-12-11','20:10','origin')], [message])
        self.assertFalse(notices)
        self.assertEqual(len(links), 1)
        self.assertEqual([(r['date'], r['time'], r['room']) for r in entries],
                         [('2026-11-27', '17:10', '3304')])

    def test_incomplete_or_ambiguous_group_assignments_stay_on_review(self):
        for suffix in (
            'VII пара с группой ИОЗ-232, VI пара.',
            'VII пара с группой ИОЗ-232, VI пара с группой ИОЗ-232.',
            'VII пара с группой ИОЗ-231, VI пара с группой ИОЗ-233.',
            'VII пара с группой ИОЗ-231, VI пара с группой ИОЗ-232, ауд. 3304.',
            'VII пара с группой ИОЗ-232 в ауд. 3304, VI пара с группой ИОЗ-231.',
            'VII пара с группой ИОЗ-232, VI пара с группой ИОЗ-231 в 20:10.',
        ):
            with self.subTest(suffix=suffix):
                base = [row('2026-12-11', '20:10', 'origin')]
                result, notices, links = apply_verified_changes(base, [post(self.prefix + suffix)])
                self.assertEqual(result, base)
                self.assertFalse(links)
                self.assertEqual(len(notices), 1)


class RetainedSourceTests(unittest.TestCase):
    def setUp(self):
        self.bulletin = post('#ИОЗ_231, #ИОЗ_232 — лекция доц. Нидерман перенесена с пятницы 11.12 '
                             'на VII-VIII пары в пятницу 27.11, ауд. 3304.')
        self.source = row('2026-12-11', '20:10', 'a')
        self.new = dict(row('2026-11-27', '18:40', 'b'), room='3304')
        self.current = [self.source, self.new]
        self.stamp = self.bulletin['date']

    def test_exact_new_slot_cancels_old_copy_and_survives_replay(self):
        history = [(self.stamp-600, [self.source]), (self.stamp+600, self.current)]
        confirmed, notices, links = apply_verified_changes(self.current, [self.bulletin], excel_history=history)
        self.assertFalse(notices)
        self.assertEqual(len(links), 1)
        moved, cancelled = confirmed
        self.assertEqual((moved['id'], moved['previous_time'], moved['previous_date']),
                         ('b', '20:10', '2026-12-11'))
        self.assertTrue(cancelled['cancelled'])
        self.assertEqual(cancelled['id'], 'a')
        self.assertEqual(apply_verified_changes(self.current, [self.bulletin], previous_schedule=confirmed),
                         (confirmed, [], links))

    def test_existing_or_disputed_destination_is_not_promoted(self):
        other = dict(self.new, teacher='Доц. Челнокова')
        other_slot = dict(self.new, time='20:10', id='c')
        for before, after, offset in (
            (self.current, self.current, 600),
            ([self.source, other], self.current, 600),
            ([self.source], [*self.current, other_slot], 600),
            ([self.source], self.current, -60),
            ([self.source], self.current, 90000),
            ([dict(self.source, room='3456')], self.current, 600),
        ):
            with self.subTest(before=before, after=after, offset=offset):
                result, notices, links = apply_verified_changes(
                    after, [self.bulletin], excel_history=[(self.stamp-600, before), (self.stamp+offset, after)])
                self.assertFalse(links)
                self.assertEqual(len(notices), 1)
                self.assertFalse(any(r.get('changed') for r in result))
