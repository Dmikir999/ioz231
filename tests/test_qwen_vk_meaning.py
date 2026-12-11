import json,unittest
from unittest.mock import patch
from scripts import qwen_vk_meaning as m
class VkMeaningTest(unittest.TestCase):
    def setUp(self):
        self.post={'id':1,'date':1773000000,'text':'#ИОЗ_231 Занятия доц. Ивановой со среды 18.03 переносятся на среду 13.05, III-IV пары, ауд. 3606.'}
        self.event={'type':'перенос','who':'Занятия доц. Ивановой','before':'со среды 18.03','after':'на среду 13.05, III-IV пары, ауд. 3606','details':''}
        self.answer={'status':'изменение','events':[self.event]}
    def mock(self,prompt,payload,seed):
        self.assertEqual(set(payload),{'text','published'})
        self.assertEqual(payload['text'],self.post['text'])
        self.assertNotIn('secret',json.dumps(payload))
        return {'reply':json.dumps(self.answer,ensure_ascii=False),'finish_reason':'stop'}
    def test_explicit_roles(self):
        r=m.infer(self.post,ask_fn=self.mock)
        self.assertEqual(r.get('finish_reason'),'stop',r.get('error'))
        op=r['semantic_answer']['операции'][0]
        self.assertEqual(op['группы'],['ИОЗ-231'])
        self.assertEqual(op['старые даты'],['2026-03-18'])
        self.assertEqual(op['новые даты'],['2026-05-13'])
        self.assertEqual(op['старые пары'],[])
        self.assertEqual(op['новые пары'],[3,4])
        self.assertEqual(op['аудитории'],['3606'])
        self.assertFalse(r['accepted_for_application'])
    def test_excel_cannot_change_semantics(self):
        with patch.object(m,'screen',return_value={'sentinel':'secret'}) as s:
            a=m.infer(dict(self.post,excel='secret'),snapshots=[{'data':'secret'}],ask_fn=self.mock)
            self.assertEqual(a.get('finish_reason'),'stop',a.get('error'))
            self.assertEqual(a['excel_screen'],{'sentinel':'secret'})
            self.assertEqual(s.call_count,1)
            s.assert_called_once_with(self.post,a['semantic_answer'],[{'data':'secret'}])
        with patch.object(m,'screen',side_effect=RuntimeError('missing snapshot')):
            b=m.infer(self.post,ask_fn=self.mock)
        self.assertEqual(a['semantic_answer'],b['semantic_answer'])
        self.assertEqual(b['finish_reason'],'stop')
    def test_fabricated_quote_rejected(self):
        self.event['after']='на 14.05, III-IV пары, ауд. 3606'
        with patch.object(m,'screen') as s:
            r=m.infer(self.post,ask_fn=self.mock)
        self.assertEqual(r['finish_reason'],'review')
        self.assertTrue(r['raw'])
        s.assert_not_called()
    def test_negative(self):
        self.post['text']='Найден телефон, обратитесь в деканат.'
        self.answer={'status':'нет замены','events':[]}
        r=m.infer(self.post,ask_fn=self.mock)
        self.assertEqual(r['semantic_answer'],{'статус':'нет замены','операции':[]})
    def test_hybrid_preserves_rules(self):
        baseline={'route':'deterministic','finish_reason':'stop','reply':'old'}
        r=m.hybrid(self.post,{'reply':'new'},baseline=baseline)
        self.assertEqual(r['reply'],'old')
        self.assertFalse(r['accepted_for_application'])
    def test_rich_meaning_survives_projection_failure(self):
        self.answer={'status':'смешанное','events':[self.event,{'type':'уточнение','who':'#ИОЗ_231','before':'','after':'','details':''}]}
        r=m.infer(self.post,ask_fn=self.mock)
        self.assertEqual(r['finish_reason'],'review')
        self.assertEqual(r['meaning']['status'],'смешанное')
        self.assertEqual(len(r['meaning']['events']),2)
