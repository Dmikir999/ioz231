import unittest
from unittest.mock import patch
from datetime import datetime,timezone
from scripts.qwen_choice_v6 import infer,inventory,coverage,plan,candidate_oracle,envelope
from scripts.qwen_excel_v6 import screen,snapshot_for

STAMP=int(datetime(2025,5,1,12,tzinfo=timezone.utc).timestamp())
def post(text):return {'id':1,'date':STAMP,'text':text}
class ChoiceTests(unittest.TestCase):
    def test_explicit_notice_no_model(self):
        p=post('#ИОЗ_231 Внесены изменения в расписание 05.05.')
        r=infer(p,selector=lambda *a:self.fail('unexpected inference'))
        self.assertEqual(r['finish_reason'],'stop')
        self.assertIn('неуточненное изменение',r['reply'])
        self.assertFalse(r['accepted_for_application'])
    def test_today_literal(self):
        p=post('#ИОЗ_231 Сегодняшнее занятие доц. Иванова перенесено на 05.05.')
        self.assertIn('2025-05-01',inventory(p)['даты'])
    def test_reject_incomplete_inventory(self):
        p=post('#ИОЗ_231 подгруппа 2 — занятия доц. Иванова 05.05 не будет.')
        a=envelope('изменение',[{'тип':'отмена','группы':['ИОЗ-231'],'преподаватели':['Иванова'],'старые даты':['2025-05-05']}])
        self.assertFalse(coverage(p,a))
    def test_choice_is_immutable(self):
        p=post('пример')
        a=envelope('нет замены'); b=envelope('неуточненное изменение')
        with patch('scripts.qwen_choice_v6.plan',return_value=([a,b],False,'test')):
            good=infer(p,selector=lambda *_:1)
            bad=infer(p,selector=lambda *_:{'choice':1,'new':2})
            off=infer(p,selector=None)
        self.assertEqual(good['model_calls'],1)
        self.assertIn('неуточненное изменение',good['reply'])
        self.assertEqual(bad['finish_reason'],'review')
        self.assertEqual(off['model_calls'],0)
        self.assertEqual(len(candidate_oracle(off)),2)
    def test_partial_not_complete(self):
        p=post('Группа ИОЗ-231\nзанятия\nГруппа ИОЗ-232\nзанятия')
        with patch('scripts.qwen_choice_v6.sections',return_value=[(0,1,'a'),(1,2,'b')]),patch('scripts.qwen_choice_v6.plan',side_effect=[([envelope('нет замены')],True,'rule'),([],False,'unknown')]):
            r=infer(p)
        self.assertEqual(r['finish_reason'],'review')
    def test_conditional_review(self):
        self.assertEqual(plan(post('#ИОЗ_231 возможно, занятий завтра не будет'))[0],[])
    def test_excel_future_and_missing(self):
        p=post('пример')
        a=envelope('изменение',[{'тип':'отмена','группы':['ИОЗ-231'],'преподаватели':['Иванова'],'старые даты':['2025-05-05']}])
        self.assertIsNone(snapshot_for(p,'ИОЗ-231',[{'group':'ИОЗ-231','imported_at':'2025-05-02T10:00:00+03:00','entries':[]}]))
        r=screen(p,a,[])
        self.assertEqual(r['operations'][0]['status'],'review')
        self.assertFalse(r['accepted_for_application'])
