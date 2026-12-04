"""The object of “а не” determines whether date, pair, or room is corrected."""
import unittest

from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson,post


class RoomContrastTests(unittest.TestCase):
    def item(self, wording):
        return post('#ИОЗ_231 — '+wording)

    def test_room_comparison_with_exact_pair_updates_only_room(self):
        for suffix in ('в ауд. 3407, а не в ауд. 3406.',
                       'не в аудитории 3406, а в аудитории 3407.'):
            with self.subTest(suffix=suffix):
                item=self.item('11.12 VIII пара доц. Нидерман пройдёт '+suffix)
                op,=parse_post(item)['operations']
                self.assertEqual((op['type'],op['field'],op['old_value'],op['new_value']),
                                 ('field_replacement','room','3406','3407'))
                base=[lesson('2026-12-11','20:10'),lesson('2026-12-11','18:40')]
                rows,report=reconcile(base,item)
                self.assertEqual(report['status'],'applicable',report)
                self.assertEqual((rows[0]['date'],rows[0]['time'],rows[0]['room'],rows[0]['previous_room']),
                                 ('2026-12-11','20:10','3407','3406'))
                self.assertEqual(rows[1],base[1])

    def test_exact_contrast_does_not_override_another_lesson_or_room(self):
        text='11.12 VIII пара доц. Нидерман пройдёт в ауд. 3407, а не в ауд. 3406.'
        for row in (dict(lesson('2026-12-11','20:10'),room='3501'),
                    lesson('2026-12-11','20:10','Доц. А.Ю. Челнокова')):
            with self.subTest(row=row):
                base=[row]
                rows,report=reconcile(base,self.item(text))
                self.assertEqual(report['status'],'review',report)
                self.assertEqual(rows,base)

    def test_before_and_after_date_are_not_guessed(self):
        text='VIII пара доц. Нидерман пройдёт в ауд. 3407, а не в ауд. 3406.'
        base=[lesson('2026-12-11','20:10')]
        rows,report=reconcile(base,self.item(text))
        self.assertEqual(report['status'],'review')
        self.assertEqual(rows,base)

    def test_shared_heading_date_is_used_but_preamble_caution_is_not_lost(self):
        message='Изменение аудиторий на пятницу, 11 декабря:\n#ИОЗ_231 — VIII пара пройдёт в ауд. 3407, а не в ауд. 3406.'
        base=[lesson('2026-12-11','20:10')]
        rows,report=reconcile(base,post(message))
        self.assertEqual(report['status'],'applicable')
        self.assertEqual(rows[0]['room'],'3407')
        rows,report=reconcile(base,post('Предварительно\n'+message))
        self.assertEqual(report['status'],'review')
        self.assertEqual(rows,base)

    def test_explicit_pair_comparison_preserves_same_day(self):
        item=self.item('Занятие доц. Нидерман 11.12 пройдёт на VIII паре, а не на VII паре.')
        op,=parse_post(item)['operations']
        self.assertEqual((op['type'],op['source_date'],op['source_pairs'],
                          op['destination_date'],op['destination_pairs']),
                         ('transfer','2026-12-11',[7],'2026-12-11',[8]))
        rows,report=reconcile([lesson('2026-12-11','18:40')],item)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(rows[0]['time'],'20:10')

    def test_contrasting_format_does_not_look_like_a_move(self):
        item=self.item('Занятие доц. Нидерман 11.12 на VIII паре состоится очно, а не онлайн.')
        op,=parse_post(item)['operations']
        self.assertEqual(op['type'],'comparison_review')
        self.assertIsNone(op['destination_date'])
        base=[lesson('2026-12-11','20:10')]
        rows,report=reconcile(base,item)
        self.assertEqual(report['status'],'review')
        self.assertEqual(rows,base)
