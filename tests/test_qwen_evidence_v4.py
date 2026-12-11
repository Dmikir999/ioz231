import json,unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from scripts.qwen_evidence_v4 import facts,repair,infer,instead_evidence
STAMP=int(datetime(2024,5,20,tzinfo=ZoneInfo('Europe/Moscow')).timestamp())

def post(text):return {'id':1,'date':STAMP,'text':text}
def answer(op,status='изменение'):return {'статус':status,'операции':[op]}

class EvidenceTests(unittest.TestCase):
    def test_inventory(self):
        p=post('#ИОЗ_232, подгруппа 5 08.11 занятия по "Английскому языку" пройдут на I-II парах в ауд. 3605.')
        f=facts(p['text'],STAMP)
        self.assertEqual(f['группы'],['ИОЗ-232'])
        self.assertEqual(f['подгруппы'],['5'])
        self.assertEqual(f['пары'],[1,2])
        self.assertEqual(f['аудитории'],['3605'])
        self.assertEqual(f['предметы'],['Английскому языку'])
    def test_instead_transfer(self):
        p=post('#ИОЗ_231 21.05 назначено занятие доц. Иванова на III паре (вместо 13.06)')
        a=answer({'тип':'назначение','группы':['ИОЗ-231'],'старые даты':['13.06'],'новые даты':['21.05'],'старые пары':[3],'новые пары':[3]})
        fixed,changes=repair(p,a)
        self.assertEqual(fixed['операции'][0]['тип'],'перенос')
        self.assertEqual(fixed['операции'][0]['старые пары'],[])
        self.assertEqual(a['операции'][0]['старые пары'],[3])
        self.assertTrue(changes)
    def test_no_invented_scope(self):
        p=post('#ИОЗ_231 21.05 назначено занятие на III паре (вместо 13.06)')
        a=answer({'тип':'назначение','группы':['ИОЗ-232'],'старые даты':['13.06'],'новые даты':['21.05'],'новые пары':[3]})
        self.assertEqual(repair(p,a)[0],a)
    def test_no_repair_if_old_pair_explicit(self):
        self.assertIsNone(instead_evidence('21.05 назначено занятие на III паре вместо 13.06 на IV паре',STAMP))
    def test_no_repair_if_second_action(self):
        self.assertIsNone(instead_evidence('21.05 назначено занятие вместо 13.06. 25.05 занятия отменены',STAMP))
    def test_pending(self):
        p=post('#ИОЗ_231 30.05 пара перенесена. О дате переноса сообщим позже')
        a=answer({'тип':'перенос','старые даты':['30.05']},'неуточненное изменение')
        f,_=repair(p,a)
        self.assertEqual(f['статус'],'изменение')
        self.assertEqual(f['операции'][0]['тип'],'ожидание переноса')
    def test_cancel_status(self):
        p=post('#ИОЗ_231 30.05 занятий не будет.')
        a=answer({'тип':'отмена','старые даты':['30.05']},'нет замены')
        self.assertEqual(repair(p,a)[0]['статус'],'изменение')
    def test_recurrence(self):
        p=post('#ИОЗ_231 занятия впредь по средам под чертой будут проходить в ауд. 3307.')
        a=answer({'тип':'периодическая аудитория','повтор':'впредь'})
        self.assertEqual(repair(p,a)[0]['операции'][0]['повтор'],'по средам под чертой')
    def test_failure_retained(self):
        out=infer(post('Завтра занятий не будет'),[],generate=lambda *a,**kw:{'finish_reason':'length'})
        self.assertNotEqual(out['finish_reason'],'stop')
    def test_mixed_status_review(self):
        p=post('Группа ИОЗ-231\n21.05 назначено занятие на III паре\nГруппа ИОЗ-232\nВнесены корректировки в расписание')
        def gen(p,*a,**kw):
            ans=answer({'тип':'назначение'}) if 'ИОЗ-231' in p['text'] else {'статус':'неуточненное изменение','операции':[]}
            return {'reply':json.dumps(ans,ensure_ascii=False),'finish_reason':'stop'}
        out=infer(p,[],generate=gen)
        self.assertEqual(out['finish_reason'],'mixed_or_invalid')
        self.assertEqual(len(out['partial_operations']),1)
