"""One scope per destination slot, without guessing addresses or subgroup membership."""
import unittest

from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class SubgroupSlotTests(unittest.TestCase):
    def scheduled(self, tail, prefix='#ИОЗ_231 — занятия ст.пр. Ерназарова пройдут в пятницу 27.11 '):
        return post(prefix+tail)

    def test_real_post_20347_does_not_assign_all_four_pairs_to_first_label(self):
        item=post('#ИСТ_231 — занятия ст.пр. Ерназарова пройдут в среду 28.10 '
                  'на V-VI парах для 2-й подгруппы, на VII-VIII парах для 1-й подгруппы. Ад. 3507.')
        parsed=parse_post(item)
        self.assertFalse(parsed['unparsed'])
        self.assertEqual([(o['groups'],o['subgroup'],o['destination_pairs'],o['destination_date'])
                          for o in parsed['operations']],[
            (['ИСТ-231'],'подгруппа 2',[5,6],'2026-10-28'),
            (['ИСТ-231'],'подгруппа 1',[7,8],'2026-10-28')])
        self.assertTrue(all(not o['rooms'] and '3507' in o['evidence']['block'] for o in parsed['operations']))
        self.assertTrue(all(o['text_issues'] for o in parsed['operations']))

    def test_conjunction_with_explicit_slots_keeps_two_independent_operations(self):
        report=parse_post(self.scheduled('на V паре для 2-й подгруппы и на VII паре для 1-й подгруппы.'))
        self.assertFalse(report['unparsed'])
        self.assertEqual([(o['subgroup'],o['destination_pairs'],o['teachers']) for o in report['operations']],
                         [('подгруппа 2',[5],['Ерназарова']),('подгруппа 1',[7],['Ерназарова'])])
        self.assertTrue(all(not o['text_issues'] for o in report['operations']))

    def test_trailing_room_not_assigned_to_both_subgroups(self):
        report=parse_post(self.scheduled('на V паре для 2-й подгруппы, а на VII паре для 1-й подгруппы, ауд. 3507.'))
        self.assertEqual(len(report['operations']),2)
        for op in report['operations']:
            self.assertEqual(op['rooms'],[])
            self.assertIn('Неясно, к какой подгруппе относится заключительная аудитория',op['text_issues'])

    def test_multiple_subgroups_with_incomplete_assignment_not_collapsed(self):
        for body in ('на V и VII парах для 2-й и 1-й подгрупп, соответственно',
                     'на V паре для 2-й подгруппы, 1-я подгруппа — уточним позже',
                     'на V паре для 2-й подгруппы, на VII паре для 1-й подгруппы 04.12'):
            with self.subTest(body=body):
                item=self.scheduled(body)
                report=parse_post(item)
                self.assertFalse(any(o['subgroup']=='подгруппа 2' and 7 in o['destination_pairs']
                                     for o in report['operations']))
                base=[lesson('2026-11-27','18:40','Ст.пр. Ерназаров')]
                after,status=reconcile(base,item)
                self.assertEqual(after,base)
                self.assertEqual(status['status'],'review')

    def test_explicit_header_subgroup_blocks_other_group_arm(self):
        item=self.scheduled('на V паре для 2-й подгруппы, на VII паре для 1-й подгруппы.',
                            '#ИОЗ_231, подгруппа 2 — занятия ст.пр. Ерназарова пройдут в пятницу 27.11 ')
        report=parse_post(item)
        self.assertEqual([(o['subgroup'],o['destination_pairs']) for o in report['operations']],
                         [('подгруппа 2',[5])])
        self.assertIn('разные подгруппы',report['unparsed'][0]['reason'])

    def test_quoted_subgroup_marker_does_not_limit_lesson_scope(self):
        item=post('#ИОЗ_231 — занятие доц. Нидерман по дисциплине «Методика для 2-й подгруппы» '
                  'пройдёт 27.11 на VII паре.')
        op,=parse_post(item)['operations']
        self.assertIsNone(op['subgroup'])
        self.assertEqual(op['destination_pairs'],[7])

    def test_accusative_scope_label_is_not_a_phantom_group(self):
        item=post('#ИОЗ_231, подгруппу 1 — занятие доц. Нидерман пройдёт 27.11 на VII паре, ауд. 3407.')
        op,=parse_post(item)['operations']
        self.assertEqual(op['groups'],['ИОЗ-231'])
        self.assertEqual(op['subgroup'],'подгруппа 1')
        base=[lesson('2026-11-27','18:40')]
        result,outcome=reconcile(base,item)
        self.assertEqual(result,base)
        self.assertEqual(outcome['status'],'review')
