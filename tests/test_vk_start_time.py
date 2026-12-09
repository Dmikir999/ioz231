"""Preserve explicit start clocks and same-day abbreviated pair changes."""
import unittest
from scripts.vk_language import parse_post, normalize

class StartTimeTests(unittest.TestCase):
    def test_real_clock_start_announcements(self):
        for stamp,text,day,kind in [
            (1782117307,'завтра экзамен доц. Закирова начнётся в 13.00.', '2026-06-23','exam'),
            (1778665454,'завтра лекции доц. Ртищевой начнутся в 13.00.', '2026-05-14','lecture')]:
            with self.subTest(text=text):
                op,=parse_post(dict(date=stamp,text='#ИОЗ_231 — '+text))['operations']
                self.assertEqual((op['type'],op['destination_dates'],op['destination_times'],op['kind']),
                                 ('scheduled',[day],['13:00'],kind))
                self.assertEqual(op['destination_pairs'],[])

    def test_real_19914_tomorrow_and_abbreviated_source_pair(self):
        op,=parse_post(dict(date=1776333348,text=(
            '#ИОЗ_231 — завтрашнее занятие доц. Зверева перенесено с I на V пару.')))['operations']
        self.assertEqual((op['source_dates'],op['destination_dates'],op['source_pairs'],op['destination_pairs']),
                         (['2026-04-17'],['2026-04-17'],[1],[5]))

    def test_dotted_date_without_start_predicate_is_not_clock(self):
        text='Занятие 13.05 пройдёт на V паре.'
        self.assertEqual(normalize(text),text)
        op,=parse_post(dict(date=1776333348,text='#ИОЗ_231 — '+text))['operations']
        self.assertEqual(op['destination_dates'],['2026-05-13'])
        self.assertEqual(op['destination_times'],[])

    def test_abbreviated_pair_does_not_invent_date(self):
        op,=parse_post(dict(date=1776333348,text=(
            '#ИОЗ_231 — занятие доц. Зверева перенесено с I на V пару.')))['operations']
        self.assertEqual(op['source_pairs'],[1])
        self.assertEqual(op['source_dates'],[])
        self.assertEqual(op['destination_dates'],[])
        self.assertTrue(op['text_issues'])
