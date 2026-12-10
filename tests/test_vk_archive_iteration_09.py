"""Archive fallback regressions. Real source fixtures, not a held-out accuracy estimate."""
import json
from pathlib import Path
import unittest
from scripts.vk_language import parse_post, _parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post

POSTS={p['id']:p for p in json.loads((Path(__file__).parent/'fixtures'/'vk_archive_iteration_09.json').read_text())}
FLAG='Расширенный архивный формат требует сверки с Excel'

class ArchiveIteration09(unittest.TestCase):
    def test_room_scope_suffixes_and_subgroups(self):
        report=parse_post(POSTS[16415])
        self.assertFalse(report['unparsed'])
        self.assertEqual([(o['groups'],o['subgroup'],o['rooms']) for o in report['operations']], [
            (['ИСТ-221'],None,['3509']), (['ИОЗ-201'],'подгруппа 1',['3603']),
            (['ЗФАН-224Я'],None,['3308']), (['РЛ-19'],None,['3307']), (['РЛ-19'],None,['3604'])])
        self.assertTrue(all(FLAG in o['flags'] for o in report['operations']))

    def test_distinct_qualifiers_for_same_group(self):
        report=parse_post(POSTS[17999])
        self.assertEqual([(o['groups'],o['subgroup'],o['rooms']) for o in report['operations']],
                         [(['РЛ-233'],'подгруппа 5',['3421']),(['РЛ-233'],'подгруппа 7',['3421'])])
        self.assertTrue(report['requires_review'])

    def test_ambiguous_trailing_qualifier_not_assigned(self):
        self.assertEqual(parse_post(POSTS[16878])['status'],'review')

    def test_named_elective_group_does_not_become_entire_course(self):
        op,=parse_post(POSTS[17762])['operations']
        self.assertEqual((op['groups'],op['subgroup'],op['source_date'],op['destination_date'],op['destination_pairs']),
                         (['РЛ-20'],'КВ 1','2024-05-28','2024-06-03',[5,6]))

    def test_table_preserves_lecture_practice_and_teacher_initials(self):
        ops=parse_post(POSTS[15324])['operations']
        self.assertEqual([(o['kind'],o['destination_date'],o['destination_pairs'],o['rooms']) for o in ops],
                         [('lecture','2022-12-19',[4],['2204']),('practice','2022-12-19',[5,6],['2204']),('practice','2022-12-17',[6],['2204'])])
        self.assertTrue(all(o['teacher_evidence']==['проф. Романовой Г.И.'] for o in ops))

    def test_table_inheritance_keeps_each_group_and_row(self):
        ops=parse_post(POSTS[15329])['operations']
        self.assertEqual([(o['groups'],o['destination_date'],o['destination_pairs'],o['rooms']) for o in ops],
                         [(['РЛ-19'],'2022-12-20',[5,6],['3207']),(['РЛ-19'],'2022-12-27',[4],['3307']),(['РЛ-193'],'2022-12-20',[7,8],['3405'])])
        self.assertTrue(all('appointment_header' in o['evidence'] for o in ops))

    def test_table_lists_dates_without_cross_product(self):
        op=parse_post(POSTS[15428])['operations'][0]
        self.assertEqual(op['destination_assignments'],[{'date':d,'pairs':[4]} for d in ['2022-11-28','2022-12-12','2022-12-26']])

    def test_table_teams_not_a_fabricated_room(self):
        op,=parse_post(POSTS[15331])['operations']
        self.assertEqual((op['mode'],op['destination_date'],op['destination_pairs'],op['rooms']),('remote','2022-12-06',[8],[]))

    def test_unrelated_section_does_not_inherit_teacher(self):
        p=post('#ИОЗ_231\nНазначены компенсационные занятия доц. Нидерман:\nГруппа ИОЗ-232\n27.11, VII пара, ауд. 3205')
        self.assertEqual(parse_post(p)['status'],'review')

    def test_explicit_cancellation_scope_not_inherited_from_wrong_group(self):
        self.assertEqual(parse_post(POSTS[15628])['status'],'review')

    def test_bad_table_row_keeps_post_unresolved(self):
        p=post('#ИОЗ_231\nНазначены компенсационные занятия доц. Нидерман:\n27.11, VII пара, ауд. 3205\n31.02, VIII пара, ауд. 3406')
        self.assertEqual(parse_post(p)['status'],'review')

    def test_mode_change_relative_date_and_explicit_groups(self):
        op,=parse_post(POSTS[10736])['operations']
        self.assertEqual((op['type'],op['mode'],op['all_day'],op['groups'],op['source_date']),
                         ('mode_change','remote',True,['ИОЗ-191','ИОЗ-192'],'2020-09-10'))

    def test_mode_change_named_teacher_and_multiple_dates(self):
        op,=parse_post(POSTS[11164])['operations']
        self.assertEqual((op['teachers'],op['teacher_evidence'],op['source_date']),(['Монаховой'],['преп. Монаховой Е.В.'],'2020-10-06'))
        op,=parse_post(POSTS[12017])['operations']
        self.assertEqual(op['source_dates'],['2021-04-03','2021-04-10'])

    def test_recurring_appointments_never_invent_dates_or_slots(self):
        op,=parse_post(POSTS[18030])['operations']
        self.assertEqual(op['recurrence'],{'weekday':'средам','week_parity':None})
        self.assertEqual((op['destination_dates'],op['destination_pairs']),([],[]))
        op,=parse_post(POSTS[11166])['operations']
        self.assertEqual((op['mode'],op['source_dates'],op['recurrence']['weekday']),('remote',[],'вторникам'))

    def test_mode_change_never_mutates_production(self):
        p=post('#ИОЗ_231\nЗавтра все занятия пройдут в MS Teams')
        base=[lesson('2026-11-27','18:40')]
        self.assertEqual(parse_post(p)['status'],'recognized')
        rows,result=reconcile(base,p)
        self.assertEqual((rows,result['status']),(base,'review'))
        p['edited']=p['date']+86400
        self.assertTrue(any('изменённой' in f for f in parse_post(p)['operations'][0]['flags']))

    def test_new_archive_scope_never_mutates_production(self):
        p=post('ВНИМАНИЕ ! #ИОЗ_231 (вкладка 4иоз)\n27.11 занятия доц. Нидерман в ауд. 3205')
        base=[lesson('2026-11-27','18:40')]
        parsed=parse_post(p)
        self.assertEqual(parsed['status'],'recognized')
        self.assertTrue(all(FLAG in o['flags'] for o in parsed['operations']))
        rows,result=reconcile(base,p)
        self.assertEqual((rows,result['status']),(base,'review'))

    def test_does_not_accept_empty_room_or_unsupported_subject_replacement(self):
        for pid in (16181,12086):
            self.assertEqual(parse_post(POSTS[pid])['status'],'review')

    def test_previous_success_keeps_exact_result(self):
        p=post('#ИОЗ_231 — завтра занятий не будет.')
        self.assertEqual(_parse_post(p)['status'],'recognized')
        self.assertEqual(parse_post(p),_parse_post(p))
