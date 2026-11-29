import unittest
from tests.test_vk_reconcile import post, lesson
from scripts.vk_reconcile import reconcile

class HistoricalInferenceTests(unittest.TestCase):
    def setUp(self):
        self.p=post('#ИОЗ_231 — занятие доц. Нидерман перенесено с пятницы 11.12 на пятницу 27.11, VII пара.')
        self.current=[lesson('2026-11-27','18:40')]
        self.old=[lesson('2026-12-11','20:10')]

    def test_unique_historical_transition(self):
        result,report=reconcile(self.current,self.p,previous_base=self.old)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(result[0]['previous_time'],'20:10')

    def test_destination_alone_insufficient(self):
        result,report=reconcile(self.current,self.p)
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,self.current)

    def test_ambiguous_history(self):
        result,report=reconcile(self.current,self.p,previous_base=self.old+[lesson('2026-12-11','18:40')])
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,self.current)

    def test_preexisting_destination(self):
        result,report=reconcile(self.current,self.p,previous_base=self.old+self.current)
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,self.current)

    def test_different_subject(self):
        result,report=reconcile(self.current,self.p,previous_base=[dict(self.old[0],subject='Другая дисциплина')])
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,self.current)
