import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from scripts.qwen_constrained_v5 import direct,bounded_schema
from scripts.qwen_evidence_v4 import facts,instead_evidence
from scripts.qwen_segmented import partition
STAMP=int(datetime(2024,5,20,tzinfo=ZoneInfo('Europe/Moscow')).timestamp())
def p(text):return {'id':1,'date':STAMP,'text':text}
class ConstrainedTests(unittest.TestCase):
    def test_literal_domains(self):
        f=facts('#ИОЗ_231 21.05 на III-IV парах в ауд. 3205',STAMP)
        props=bounded_schema(f)['properties']['операции']['items']['properties']
        self.assertEqual(props['новые пары']['items']['enum'],[3,4])
        self.assertEqual(props['группы']['items']['enum'],['ИОЗ-231'])
        self.assertEqual(props['старые даты']['items']['enum'],['2024-05-21'])
    def test_unspecified(self):
        self.assertEqual(direct(p('#ИОЗ_231 Внесены корректировки в расписание проф. Иванова'))['статус'],'неуточненное изменение')
        self.assertIsNone(direct(p('#ИОЗ_231 Внесены корректировки в расписание: занятия 21.05 отменены')))
    def test_remote_scope(self):
        a=direct(p('Завтра все занятия института гуманитарных наук пройдут в СФЕРУМ.\nНиже прикрепляем файлы со ссылками #ИОЗ_231'))
        self.assertEqual(a['операции'][0]['охват'],'весь институт')
        self.assertEqual(a['операции'][0]['старые даты'],['2024-05-21'])
        self.assertIsNone(direct(p('Завтра все занятия института гуманитарных наук пройдут в СФЕРУМ.\nЗанятия 22.05 отменены.')))
    def test_links_not_change(self):
        self.assertEqual(direct(p('#ИОЗ_231 совместные дистанционные занятия с группой ИОЗ-232 будут проходить по ссылкам группы ИОЗ-232.'))['статус'],'нет замены')
        self.assertIsNone(direct(p('#ИОЗ_231 теперь совместные дистанционные занятия с группой ИОЗ-232 будут проходить по ссылкам группы ИОЗ-232.')))
    def test_punctuation(self):
        self.assertIsNotNone(instead_evidence('21.05 назначено занятие на III паре вместо пятницы 13.06.',STAMP))
    def test_tab_metadata(self):
        self.assertIsNotNone(partition('ВНИМАНИЕ #РЛ_23 (вкладка 1рл)\nГруппа РЛ-232 3 п/г 11.06 назначены занятия на III паре\nГруппа РЛ-233 2 п/г 12.06 назначены занятия на IV паре'))
