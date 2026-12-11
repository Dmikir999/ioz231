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

    def test_universal_foreign_group_transfer(self):
        p=post('#ПОБИ_241 — занятия доц. Иванова перенесены с 05.05 на 06.05 на III паре, ауд. 3205.')
        candidates,unique,reason=plan(p)
        self.assertEqual(reason,'universal source grammar')
        self.assertTrue(unique)
        op=candidates[0]['операции'][0]
        self.assertEqual(op['группы'],['ПОБИ-241'])
        self.assertEqual(op['старые даты'],['2025-05-05'])
        self.assertEqual(op['новые даты'],['2025-05-06'])
        self.assertEqual(op['старые пары'],[])
        self.assertEqual(op['новые пары'],[3])
    def test_status_choice_is_used(self):
        p=post('Информационный текст без параметров.')
        c,unique,reason=plan(p)
        self.assertEqual(reason,'bounded status classification')
        self.assertEqual(len(c),2)
        self.assertFalse(unique)
    def test_admin_route(self):
        p=post('Информация о трудоустройстве для магистрантов')
        c,unique,reason=plan(p)
        self.assertTrue(unique)
        self.assertEqual(c[0]['статус'],'нет замены')

    def test_real_historical_excel_room(self):
        import json
        from pathlib import Path
        c=next(x for x in json.loads(Path('tests/qwen_relation_development.json').read_text())['cases'] if x['post']['id']==20505)
        snap=json.loads(Path('tests/fixtures/qwen_context_20261127.json').read_text())
        a=envelope('изменение',[{'тип':'аудитория','группы':['ИОЗ-231'],'преподаватели':['Козловой'],'старые даты':['2026-12-08'],'аудитории':['3307']}])
        result=screen(c['post'],a,[snap])
        self.assertEqual(result['operations'][0]['status'],'source_exists',result)
        self.assertEqual(set(result['operations'][0]['source_row_ids']),{'c7aa5e464b2fda','5183e6bc7b12ce'})
        self.assertFalse(result['accepted_for_application'])
        future=dict(snap,imported_at='2026-12-31T12:00:00+03:00')
        self.assertEqual(screen(c['post'],a,[future])['operations'][0]['status'],'review')

    def test_excel_destination_conflict(self):
        p=post('занятия доц. Иванова перенесены')
        snap={'group':'ИОЗ-231','imported_at':'2025-04-30T12:00:00+03:00','pairs':{'1':['09:00','10:20']},
              'entries':[{'id':'one','source':'base','group':'ИОЗ-231','date':'2025-05-05','time':'09:00','teacher':'Доц. А.А. Иванов'},
                         {'id':'two','source':'base','group':'ИОЗ-231','date':'2025-05-06','time':'09:00','teacher':'Доц. В.В. Петров'}]}
        a=envelope('изменение',[{'тип':'перенос','группы':['ИОЗ-231'],'преподаватели':['Иванова'],'старые даты':['2025-05-05'],'новые даты':['2025-05-06'],'старые пары':[1],'новые пары':[1]}])
        r=screen(p,a,[snap])
        self.assertFalse(r['operations'][0]['destination_clear'],r)
        self.assertEqual(r['operations'][0]['status'],'review')
        self.assertFalse(r['accepted_for_application'])
        clear=dict(snap,entries=snap['entries'][:1])
        self.assertTrue(screen(p,a,[clear])['operations'][0]['destination_clear'])

    def test_pending_explicit(self):
        c,unique,reason=plan(post('#ПОБИ_241 — 05.05 занятие доц. Иванова перенесено. О дате переноса сообщим позже.'))
        self.assertTrue(unique,reason)
        self.assertEqual(c[0]['операции'][0]['тип'],'ожидание переноса')
        self.assertEqual(c[0]['операции'][0]['старые даты'],['2025-05-05'])
