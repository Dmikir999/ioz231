"""Publication gate: compensation notices must not mutate indistinguishable ordinary lessons."""
import unittest
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import post, lesson

class CompensationGuardTests(unittest.TestCase):
    def test_compensatory_cancel_does_not_cancel_regular(self):
        base=[lesson('2026-11-26','18:40')]
        p=post('#ИОЗ_231 — компенсационного занятия доц. Нидерман сегодня не будет.')
        result,report=reconcile(base,p)
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_compensatory_room_does_not_change_regular(self):
        base=[lesson('2026-11-26','18:40')]
        p=post('#ИОЗ_231 — компенсационные занятия доц. Нидерман сегодня пройдут в ауд. 3509.')
        result,report=reconcile(base,p)
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_regular_cancel_still_works(self):
        base=[lesson('2026-11-26','18:40')]
        result,report=reconcile(base,post('#ИОЗ_231 — сегодня занятия доц. Нидерман на VII паре не будет.'))
        self.assertEqual(report['status'],'applicable')
        self.assertTrue(result[0]['cancelled'])

    def test_regular_room_still_works(self):
        base=[lesson('2026-11-26','18:40')]
        result,report=reconcile(base,post('#ИОЗ_231 — сегодня занятие доц. Нидерман на VII паре пройдёт в ауд. 3509.'))
        self.assertEqual(report['status'],'applicable')
        self.assertEqual(result[0]['room'],'3509')
