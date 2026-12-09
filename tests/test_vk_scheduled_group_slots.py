import unittest
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson

class ScheduledGroupSlotsTests(unittest.TestCase):
    def notice(self,tail='на VI паре с группой ИОЗ-221, на VII паре с группой ИОЗ-231. Ауд. 3210.'):
        return dict(id=20038,date=1779965675,owner_id=-70091881,text=(
            '#ИОЗ_221, #ИОЗ_231 — зачётные занятия асс. Блиновой пройдут в пятницу 05.06: '+tail))

    def test_only_named_group_gets_seventh_pair(self):
        item=self.notice();parsed=parse_post(item)
        self.assertFalse(parsed['unparsed'])
        self.assertEqual([(o['groups'],o['destination_pairs']) for o in parsed['operations']],
                         [(['ИОЗ-221'],[6]),(['ИОЗ-231'],[7])])
        rows=[lesson('2026-06-05','17:10','Асс. Блинова'),lesson('2026-06-05','18:40','Асс. Блинова')]
        updated,report=reconcile(rows,item)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(updated[0],rows[0])
        self.assertEqual(updated[1]['room'],'3210')

    def test_missing_group_label_does_not_broaden_assignment(self):
        item=self.notice('на VI паре с группой ИОЗ-221, на VII паре. Ауд. 3210.')
        rows=[lesson('2026-06-05','17:10','Асс. Блинова'),lesson('2026-06-05','18:40','Асс. Блинова')]
        updated,report=reconcile(rows,item)
        self.assertEqual(report['status'],'review')
        self.assertEqual(updated,rows)
