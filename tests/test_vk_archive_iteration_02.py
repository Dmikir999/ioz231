"""Regression tests from the original VK archive, not independent holdout."""
import json
import unittest
from pathlib import Path
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson

POSTS = {p['id']: p for p in json.loads(
    (Path(__file__).parent/'fixtures'/'vk_archive_iteration_02.json').read_text(encoding='utf-8'))}

class ArchiveIteration02Tests(unittest.TestCase):
    def test_exam_destinations_and_subgroup(self):
        report = parse_post(POSTS[18964])
        self.assertFalse(report['unparsed'])
        self.assertEqual([(o['type'], o['teachers'], o['destination_date'], o['destination_times'], o['rooms'], o['subgroup']) for o in report['operations']], [
            ('transfer', ['Малхозова'], '2025-06-30', ['11:00'], ['3307'], 'подгруппа 1'),
            ('transfer', ['Исаков'], '2025-07-05', ['11:00'], ['3607'], 'подгруппа 1')])
        self.assertTrue(all(o['kind']=='exam' and not o['source_dates'] for o in report['operations']))
        self.assertTrue(report['requires_review'])

    def test_exam_never_mutates_without_source_and_subgroup(self):
        entries=[dict(lesson('2025-06-30','11:00','Доц. Малхозова'),kind='Экзамен'),
                 dict(lesson('2025-07-05','11:00','Проф. Исаков'),kind='Экзамен')]
        updated,report=reconcile(entries,POSTS[18964])
        self.assertEqual(updated,entries)
        self.assertEqual(report['status'],'review')

    def test_room_teacher_associations_not_cross_product(self):
        report=parse_post(POSTS[19233])
        self.assertFalse(report['unparsed'])
        self.assertEqual([(o['teachers'],o['rooms'],o['destination_date'],o['destination_pairs'],o['groups']) for o in report['operations']], [
            (['Звонаревой'],['3207'],'2025-10-09',[2,3],['ИОЗ-231','ИОЗ-232']),
            (['Масловой'],['3508'],'2025-10-09',[2,3],['ИОЗ-231','ИОЗ-232'])])
        self.assertTrue(report['requires_review'])

    def test_shared_ranges_do_not_auto_assign(self):
        entries=[lesson('2025-10-09','11:00','Доц. Звонарева'),lesson('2025-10-09','12:40','Доц. Маслова')]
        updated,report=reconcile(entries,POSTS[19233])
        self.assertEqual(updated,entries)
        self.assertEqual(report['status'],'review')

    def test_incomplete_or_conflicting_exam_arms_are_not_applied(self):
        original=POSTS[18964]
        entries=[dict(lesson('2025-06-30','11:00','Доц. Малхозова'),kind='Экзамен')]
        for old,new in [('в субботу 05.07','в пятницу 05.07'),('с 11.00 в ауд. 3607','с 11.00'),('проф. Исаков','доц. Малхозова'),('у 1п/г','у 2п/г')]:
            with self.subTest(new=new):
                post=dict(original,text=original['text'].replace(old,new))
                updated,report=reconcile(entries,post)
                self.assertEqual(updated,entries)
                self.assertEqual(report['status'],'review')

    def test_incomplete_or_conditional_room_list_is_not_applied(self):
        original=POSTS[19233]
        entries=[lesson('2025-10-09','11:00','Доц. Звонарева')]
        for old,new in [('доц. Масловой в ауд. 3508','доц. Масловой'),('в этот четверг 09.10','возможно в этот четверг 09.10'),('доц. Масловой','доц. Звонаревой')]:
            with self.subTest(new=new):
                post=dict(original,text=original['text'].replace(old,new))
                updated,report=reconcile(entries,post)
                self.assertEqual(updated,entries)
                self.assertEqual(report['status'],'review')

    def test_relative_transfers_from_real_posts(self):
        expected = {17573: ('2024-03-13','2024-04-24',[]),
                    18018: ('2024-09-10','2024-11-19',[]),
                    18140: ('2024-10-02','2024-11-13',[5]),
                    17860: (None,'2024-06-27',[])}
        for pid,(origin,dest,pairs) in expected.items():
            with self.subTest(pid=pid):
                report=parse_post(POSTS[pid])
                self.assertFalse(report['unparsed'],report)
                op,=report['operations']
                self.assertEqual((op['type'],op['source_date'],op['destination_date'],op['destination_pairs']),('transfer',origin,dest,pairs))
                self.assertTrue(report['requires_review'])

    def test_relative_origin_can_apply_with_unique_excel_lesson(self):
        from tests.test_vk_reconcile import post
        notice=post('#ИОЗ_231 — Сегодняшнее занятие доц. Нидерман перенесено на пятницу 27.11, V парой, ауд. 3304.')
        base=[lesson('2026-11-26','18:40')]
        updated,report=reconcile(base,notice)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual((updated[0]['date'],updated[0]['time'],updated[0]['room']),('2026-11-27','15:40','3304'))
        self.assertEqual(updated[0]['previous_date'],'2026-11-26')
        for bad in ([*base,lesson('2026-11-26','20:10')], []):
            changed,report=reconcile(bad,notice)
            self.assertEqual(changed,bad)
            self.assertEqual(report['status'],'review')
        for modified in (dict(notice,edited=notice['date']+86400), dict(notice,text=notice['text'].replace('пятницу','субботу'))):
            changed,report=reconcile(base,modified)
            self.assertEqual(changed,base)
            self.assertEqual(report['status'],'review')
