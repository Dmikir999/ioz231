"""Text evidence in media posts must preserve unknown scope and attachment guards."""
import unittest
from scripts.vk_language import parse_post

class MediaTextTests(unittest.TestCase):
    def test_subject_exam_date_is_preserved_with_attachment_review(self):
        item=dict(date=1780876800,text=(
            '#РЛ_251.2\nЭкзамен по дисциплине "Латинский язык" пройдет 27.06 (суббота)'),
            attachments=[dict(type='photo',owner_id=-70091881,id=457239654)])
        parsed=parse_post(item)
        op,=parsed['operations']
        self.assertEqual(op['destination_dates'],['2026-06-27'])
        self.assertEqual(op['subject_evidence'],['Латинский язык'])
        self.assertEqual(op['groups'],['РЛ-251.2'])
        self.assertEqual(op['destination_pairs'],[])
        self.assertTrue(parsed['requires_review'])
        self.assertTrue(any('Вложение' in x['reason'] for x in parsed['unparsed']))

    def test_assigned_exam_preserves_source_and_destination(self):
        parsed=parse_post(dict(date=1781000000,text=(
            '#ФМК_251\n01.07 (среда) назначен экзамен Проф. С.А. Васильева (вместо 30.06)')))
        op,=parsed['operations']
        self.assertEqual((op['type'],op['source_dates'],op['destination_dates']),
                         ('transfer',['2026-06-30'],['2026-07-01']))
        self.assertEqual(op['teachers'],['Васильева'])
        self.assertEqual(op['destination_times'],[])

    def test_unsupported_group_heading_does_not_inherit_previous_group(self):
        parsed=parse_post(dict(date=1781000000,text=(
            'Группа ИОЗ-231\n01.07 назначено занятие доц. Ивановой на V паре\n'
            'Группа РЛ-25 (3 группа)\n30.06 назначен экзамен проф. Васильева (вместо 04.07)\n'
            'Группа ИОЗ-232\n01.07 назначено занятие доц. Петровой на VI паре')))
        safe=[op for op in parsed['operations'] if not op['text_issues']]
        self.assertEqual([(op['groups'],op['teachers']) for op in safe],
                         [(['ИОЗ-231'],['Ивановой']),(['ИОЗ-232'],['Петровой'])])
        affected=[op for op in parsed['operations'] if op['teachers']==['Васильева']]
        self.assertTrue(affected or parsed['unparsed'])
        self.assertTrue(all(op['text_issues'] for op in affected))
