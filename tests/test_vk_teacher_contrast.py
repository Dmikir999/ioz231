"""Explicit teacher contrast changes a field, not a lesson slot."""
import unittest
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class TeacherContrastTests(unittest.TestCase):
    def item(self,wording,group='#ИОЗ_231'):
        return post(group+' — '+wording+'.')

    def test_exact_contrast_swaps_teacher_but_keeps_date_time_room(self):
        for suffix in ('занятие проведёт доц. Челнокова, а не доц. Нидерман',
                       'занятие проведёт не доц. Нидерман, а доц. Челнокова',
                       'вместо доц. Нидерман занятие проведёт доц. Челнокова'):
            p=self.item('11.12 VIII пара, '+suffix)
            base=[lesson('2026-12-11','20:10'),lesson('2026-12-10','18:40','Доц. А.Ю. Челнокова')]
            op,=parse_post(p)['operations']
            self.assertEqual((op['type'],op['field']),('field_replacement','teacher'))
            after,report=reconcile(base,p)
            self.assertEqual(report['status'],'applicable',report)
            self.assertEqual(after[0]['teacher'],'Доц. А.Ю. Челнокова')
            self.assertEqual(after[0]['previous_teacher'],base[0]['teacher'])
            for k in ('date','time','end','room','subject'):
                self.assertEqual(after[0][k],base[0][k])
            self.assertEqual(after[1],base[1])

    def test_missing_known_teacher_wrong_source_or_parallel_remains_review(self):
        p=self.item('11.12 VIII пара, занятие проведёт доц. Челнокова, а не доц. Нидерман')
        someone_else=lesson('2026-12-11','20:10','Доц. А.Ю. Челнокова')
        catalogue=[lesson('2026-12-10','18:40','Доц. А.Ю. Челнокова'),lesson('2026-12-09','18:40')]
        for base in ([lesson('2026-12-11','20:10')], [someone_else,*catalogue],
                     [dict(lesson('2026-12-11','20:10'),parallel_id='split'),*catalogue]):
            after,report=reconcile(base,p)
            self.assertEqual(report['status'],'review')
            self.assertEqual(after,base)

    def test_scope_and_time_not_guessed(self):
        base=[lesson('2026-12-11','20:10'),lesson('2026-12-10','18:40','Доц. А.Ю. Челнокова')]
        suffix='занятие проведёт доц. Челнокова, а не доц. Нидерман'
        for wording,group in ((suffix,'#ИОЗ_231'),('11.12 '+suffix,'#ИОЗ_231'),
                              ('Предварительно 11.12 VIII пара, '+suffix,'#ИОЗ_231'),
                              ('11.12 VIII пара, '+suffix,'#ИОЗ_231, подгруппа 2'),
                              ('11.12 VIII пара, '+suffix,'#ИОЗ_232')):
            after,report=reconcile(base,self.item(wording,group))
            self.assertNotEqual(report['status'],'applicable')
            self.assertEqual(after,base)
