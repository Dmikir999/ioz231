import unittest,json
from datetime import datetime,timezone
from scripts.qwen_v7 import admin,candidates,baseline_info,decode_relations,literal_inventory,semantic_parts,infer,similar_examples,explicit_contrast
STAMP=int(datetime(2025,5,1,12,tzinfo=timezone.utc).timestamp())
def p(t):return {'id':1,'date':STAMP,'text':t}
class V7Tests(unittest.TestCase):
    def test_reference_not_change(self):
        for text in ('Регистрация по ссылке: https://example.com','✅ Список подгрупп #ИОЗ_231 для ГИА','✅ #ИОЗ_231 — сессия опубликована по ссылке в закреплённом посте.'):
            r=infer(p(text),choice_fn=lambda *a:self.fail('model called'))
            self.assertEqual(json.loads(r['reply'])['статус'],'нет замены',r)
            self.assertEqual(r['model_calls'],0)
    def test_explicit_notice(self):
        r=infer(p('#ИОЗ_231 — по средам уточнены даты занятий доц. Иванова.'),offline=True)
        self.assertEqual(json.loads(r['reply'])['статус'],'неуточненное изменение')
    def test_baseline_contrast(self):
        post=p('#ИОЗ_231 — занятие доц. Иванова пройдёт 06.05 на V паре, а не 05.05.')
        raw,b=baseline_info(post);r=infer(post,offline=True)
        self.assertIsNotNone(r['baseline_raw'])
        self.assertEqual(r['baseline_projection'],b)
        self.assertEqual(json.loads(r['reply'])['операции'][0]['старые даты'],['2025-05-05'])
    def test_recurrence_does_not_disappear(self):
        post=p('#ИОЗ_231 — занятия доц. Иванова будут проходить по средам на V паре.')
        f=literal_inventory(post)
        self.assertIn('по средам',f['периодичность'])
        raw={'status':'change','operations':[{'t':'recurrence','g':[0],'n':[0],'q':[0],'c':[0]}]}
        r=decode_relations(f,raw)
        self.assertEqual(r['operations'][0]['q'],[5])
        self.assertTrue(r['requires_review'])
        raw['operations'][0]['q']=[99]
        with self.assertRaises(ValueError):decode_relations(f,raw)
    def test_bad_role_rejected(self):
        f=literal_inventory(p('#ИОЗ_231 — занятие доц. Иванова 05.05 не будет.'))
        with self.assertRaises(ValueError):decode_relations(f,{'status':'change','operations':[{'t':'cancel','g':[0],'n':[0],'d':[0]}]})
    def test_segment_offsets(self):
        t='#ИОЗ_231 — В понедельник 05.05 занятие доц. Иванова пройдёт на V паре. Во вторник 06.05 занятие доц. Петрова пройдёт на VI паре.'
        parts=semantic_parts(p(t))
        self.assertEqual(len(parts),2)
        for part in parts:
            self.assertEqual(t[part['start']:part['end']],part['text'])
            self.assertIn('#ИОЗ_231',part['context'])
    def test_excel_before_model_and_relations_fallback(self):
        post=p('#ИОЗ_231 — 05.05 занятия доц. Иванова пройдут на V паре, ауд. 3205.')
        seen=[]
        def choice(post,pool,reports,mode,library):
            self.assertEqual(len(pool),len(reports));seen.append(True);return None,{}
        def rel(*args):return None,{}
        r=infer(post,choice_fn=choice,relation_fn=rel)
        self.assertTrue(seen,r)
        self.assertEqual(r['model_calls'],2)
        self.assertFalse(r['accepted_for_application'])
    def test_historical_retrieval_no_future_or_copy(self):
        old={'id':2,'date':STAMP-100,'text':'Список подгрупп','expected':{'статус':'нет замены','операции':[]}}
        new=dict(old,id=3,date=STAMP+100)
        copy=dict(old,id=4,text='Регистрация по ссылке')
        self.assertEqual([x['id'] for x in similar_examples(p('Регистрация по ссылке'),[old,new,copy])],[2])
