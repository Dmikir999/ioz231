"""Do not confuse negation of the change, location, or time with no lesson."""
import unittest

from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson,post


class NegativeIntentTests(unittest.TestCase):
    def assert_review(self,text,kind):
        item=post(text)
        parsed=parse_post(item)
        op,=parsed['operations']
        self.assertEqual(op['type'],kind,parsed)
        self.assertTrue(op['intent_evidence'])
        self.assertTrue(parsed['requires_review'])
        base=[lesson('2026-12-11','20:10')]
        entries,report=reconcile(base,item)
        self.assertEqual(report['status'],'review',report)
        self.assertEqual(entries,base)

    def test_withdrawing_change_never_cancels_the_lesson(self):
        for text in (
            'Переноса занятия доц. Нидерман 11.12 на VIII паре не будет.',
            'Отменяется отмена занятия доц. Нидерман 11.12 на VIII паре.',
            'Отменён ранее объявленный перенос занятия доц. Нидерман 11.12 на VIII паре.',
            'Перенос VIII пары доц. Нидерман 11.12 не состоится.',
            'Перенос VIII пары доц. Нидерман 11.12 аннулирован.',
            'Для занятия доц. Нидерман 11.12 на VIII паре не будет никаких изменений.',
        ):
            with self.subTest(text=text):
                self.assert_review('#ИОЗ_231 — '+text,'withdrawal')

    def test_denial_is_not_a_cancellation_or_a_new_transfer(self):
        for text in (
            'Занятие доц. Нидерман 11.12 на VIII паре не отменено.',
            'Занятие доц. Нидерман 11.12 на VIII паре не будет отменено.',
            'Занятие доц. Нидерман 11.12 на VIII паре не переносится.',
            'Занятие доц. Нидерман не переносится с VIII пары 11.12 на VII пару 27.11.',
        ):
            with self.subTest(text=text):
                self.assert_review('#ИОЗ_231 — '+text,'denial')

    def test_place_or_time_negative_is_not_a_cancellation(self):
        for text in (
            'Занятия доц. Нидерман 11.12 не будет в прежней аудитории 3406.',
            'Занятие доц. Нидерман 11.12 не состоится в ауд. 3406, а пройдёт в ауд. 3407.',
            'Занятие доц. Нидерман 11.12 не состоится в прежнее время.',
            'Занятия доц. Нидерман 11.12 в ауд. 3406 не будет.',
        ):
            with self.subTest(text=text):
                self.assert_review('#ИОЗ_231 — '+text,'limited_negation')

    def test_withdrawal_heading_is_preserved(self):
        self.assert_review('Отмена переноса\n#ИОЗ_231 — VIII пара 11.12, занятие доц. Нидерман.','withdrawal')

    def test_explicit_cancellation_with_unscheduled_compensation_still_applies(self):
        # Real VK usage: "завтра ... не будет. О восстановлении сообщим отдельно" (#20358).
        for ending in ('занятий доц. Нидерман не будет. О восстановлении сообщим отдельно.',
                       'занятия доц. Нидерман не будут проводиться.',
                       'занятие доц. Нидерман не пройдёт.'):
            with self.subTest(ending=ending):
                item=post('#ИОЗ_231 — 11.12 VIII пара: '+ending)
                op,=parse_post(item)['operations']
                self.assertEqual(op['type'],'cancel')
                base=[lesson('2026-12-11','20:10')]
                entries,report=reconcile(base,item)
                self.assertEqual(report['status'],'applicable',report)
                self.assertTrue(entries[0]['cancelled'])
                self.assertNotIn('cancelled',base[0])

    def test_change_vocabulary_inside_quoted_subject_is_not_negation(self):
        item=post('#ИОЗ_231 — занятие доц. Нидерман по дисциплине «Перенос памятников» '
                  '11.12 на VIII паре не состоится.')
        op,=parse_post(item)['operations']
        self.assertEqual(op['type'],'cancel')
        base=[dict(lesson('2026-12-11','20:10'),subject='Перенос памятников')]
        result,report=reconcile(base,item)
        self.assertEqual(report['status'],'applicable',report)
        self.assertTrue(result[0]['cancelled'])

    def test_title_does_not_supply_lesson_date_pair_or_room(self):
        item=post('#ИОЗ_231 — занятие доц. Нидерман по дисциплине «Лекция 03.10, VII пара, ауд. 3205» '
                  '11.12 на VIII паре не состоится.')
        op,=parse_post(item)['operations']
        self.assertEqual((op['source_dates'],op['source_pairs'],op['rooms'],op['kind']),
                         (['2026-12-11'],[8],[],None))
