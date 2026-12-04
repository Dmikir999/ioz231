"""Specific groups in lesson rows take precedence over a valid cohort heading."""
import unittest

from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class InlineLessonGroupsTests(unittest.TestCase):
    def test_real_post_20275_does_not_inflate_explicit_groups_to_whole_cohort(self):
        item=post('Группа ФМК-25\n'
                  '10.10 (суббота) занятия Проф. Л.В. Маркиной пройдут на III-IV парах\n'
                  '10.10 (суббота) занятие ФМК-252 Ст. преп. О.В. Кузьминой пройдет на II паре\n'
                  '10.10 (суббота) занятие ФМК-251 Ст. преп. О.В. Кузьминой пройдет на III паре')
        result=parse_post(item)
        self.assertFalse(result['unparsed'])
        self.assertEqual([(o['groups'],o['destination_pairs'],o['destination_date']) for o in result['operations']],
                         [(['ФМК-25'],[3,4],'2026-10-10'),
                          (['ФМК-252'],[2],'2026-10-10'),
                          (['ФМК-251'],[3],'2026-10-10')])
        self.assertIn('ФМК-252',result['operations'][1]['evidence']['statement'])

    def test_explicit_target_and_neighbour_cancellations_are_isolated(self):
        item=post('Группа ИОЗ-23\n'
                  '11.12 занятие ИОЗ-232 доц. Нидерман на VII паре отменено.\n'
                  '11.12 занятие ИОЗ-231 доц. Нидерман на VIII паре отменено.')
        rows=[lesson('2026-12-11','18:40'),lesson('2026-12-11','20:10')]
        amended,report=reconcile(rows,item)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(amended[0],rows[0])
        self.assertTrue(amended[1]['cancelled'])

    def test_incompatible_heading_and_inside_group_require_review(self):
        for heading,inside in [('#ИОЗ_231','ИОЗ-232'),('#ИОЗ_232','ИОЗ-231'),
                               ('#ИОЗ_24','ИОЗ-231'),('#ИСТ_23','ИОЗ-231')]:
            with self.subTest(heading=heading,inside=inside):
                item=post(f'{heading} — 11.12 занятие {inside} доц. Нидерман на VIII паре отменено.')
                result=parse_post(item)
                self.assertFalse(result['operations'])
                self.assertIn('ИОЗ-231',result['unparsed'][0]['groups'])
                rows=[lesson('2026-12-11','20:10')]
                amended,report=reconcile(rows,item)
                self.assertEqual(report['status'],'review')
                self.assertEqual(amended,rows)

    def test_inside_group_preserves_explicit_subgroup_guard(self):
        item=post('Группа ИОЗ-23\nПодгруппа 2:\n'
                  '11.12 занятие ИОЗ-231 доц. Нидерман на VIII паре отменено.')
        op,=parse_post(item)['operations']
        self.assertEqual((op['groups'],op['subgroup']),(['ИОЗ-231'],'подгруппа 2'))
        rows=[lesson('2026-12-11','20:10')]
        amended,report=reconcile(rows,item)
        self.assertEqual(report['status'],'review')
        self.assertEqual(amended,rows)

    def test_group_inside_quoted_subject_or_comparison_does_not_retarget(self):
        item=post('#ИОЗ_232 — занятие доц. Нидерман по дисциплине «Занятие ИОЗ-231 доц. Иванова» '
                  'пройдёт 27.11 на VII паре.')
        op,=parse_post(item)['operations']
        self.assertEqual(op['groups'],['ИОЗ-232'])
        item=post('#ИОЗ_231 — не занятие ИОЗ-232 доц. Нидерман пройдёт 27.11 на VII паре.')
        result=parse_post(item)
        self.assertFalse(result['operations'])
        self.assertTrue(result['unparsed'])

    def test_same_inline_and_structural_group_is_not_a_conflict(self):
        item=post('#ИОЗ_231 — 11.12 занятие ИОЗ-231 доц. Нидерман на VIII паре отменено.')
        report=parse_post(item)
        self.assertFalse(report['unparsed'])
        self.assertEqual(report['operations'][0]['groups'],['ИОЗ-231'])


class NamedTeacherSlotsTests(unittest.TestCase):
    def test_real_post_20242_separates_teachers_and_does_not_copy_room(self):
        item=post('#ИСТ_241 — во вторник 06.10 на III паре состоится занятие доц. Казениной '
                  'и на IV паре занятие доц. Щулепниковой в ауд. 3605.')
        result=parse_post(item)
        self.assertFalse(result['unparsed'])
        self.assertEqual([(o['teachers'],o['destination_pairs'],o['rooms'],o['destination_date'])
                          for o in result['operations']],[
            (['Казениной'],[3],[],'2026-10-06'),(['Щулепниковой'],[4],['3605'],'2026-10-06')])

    def test_missing_own_pair_keeps_multiple_teachers_on_review(self):
        item=post('#ИОЗ_231 — 27.11 на VII паре состоится занятие доц. Нидерман '
                  'и занятие доц. Водолазова в ауд. 3605.')
        result=parse_post(item)
        self.assertTrue(result['requires_review'])
        self.assertFalse(any(o['teachers']==['Нидерман'] and o['rooms']==['3605']
                             for o in result['operations']))
