import unittest,json
from datetime import datetime,timezone
from scripts.qwen_v71 import admin,candidates,baseline_info,decode_relations,literal_inventory,semantic_parts,infer,similar_examples,explicit_contrast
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
        def choice(post,pool,reports,mode,library,context):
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

    def test_plural_subgroups_preserved(self):
        post=p('#ИОЗ_231, подгруппы 3 и 5 — занятия доц. Иванова перенесены с 05.05 на 06.05.')
        f=literal_inventory(post)
        self.assertEqual(set(f['подгруппы']),{'3','5'})
    def test_vacancy_conditional_is_not_schedule(self):
        r=infer(p('ВАКАНСИИ ДЛЯ СТУДЕНТОВ. Если нет опыта, обращайтесь.'),offline=True)
        self.assertEqual(json.loads(r['reply'])['статус'],'нет замены')
    def test_schema_requires_only_nonempty_fields(self):
        from scripts.qwen_v71 import relation_schema
        f=literal_inventory(p('#ИОЗ_231 — занятие доц. Иванова 05.05 не будет.'))
        props=relation_schema(f)['properties']['operations']['items']
        self.assertIn('s',props['required'])
        self.assertIn('n',props['required'])
        self.assertNotIn('r',props['properties'])
    def test_excel_context_historical(self):
        from scripts.qwen_v71 import excel_context
        from pathlib import Path
        c=next(x for x in json.loads(Path('tests/qwen_relation_development.json').read_text())['cases'] if x['post']['id']==20505)
        snap=json.loads(Path('tests/fixtures/qwen_context_20261127.json').read_text())
        r=excel_context(c['post'],[snap])
        self.assertEqual(r['status'],'available',r)
        self.assertEqual({x['date'] for x in r['rows']},{'2026-12-08'})
        self.assertEqual({x['row_id'] for x in r['rows'] if x['teacher_match']},{'c7aa5e464b2fda','5183e6bc7b12ce'})
        self.assertEqual(excel_context(c['post'],[dict(snap,imported_at='2026-12-31T12:00:00+03:00')])['rows'],[])
    def test_relation_metric_detects_wrong_association(self):
        from scripts.qwen_link_metrics import field_counts
        case=p('#ИОЗ_231')
        a={'тип':'аудитория','группы':['ИОЗ-231'],'преподаватели':['Иванова'],'старые даты':['2025-05-05'],'аудитории':['3205']}
        b=dict(a,преподаватели=['Петрова'],аудитории=['3305'])
        case['expected']={'статус':'изменение','операции':[a,b]}
        wrong={'статус':'изменение','операции':[dict(a,аудитории=['3305']),dict(b,аудитории=['3205'])]}
        self.assertEqual(field_counts(case,json.dumps(wrong))['room']['tp'],0)
        self.assertEqual(field_counts(case,json.dumps(case['expected']))['room']['tp'],2)

    def test_previously_correct_offline_preserved(self):
        from pathlib import Path
        from scripts.qwen_v4_benchmark import safe_score
        ids={18867,18535,20235,20044,20279,18822,18669,18510,18991,18828,19757,19682,19272,18668,19619,19683,19212,19993,19939,19077,19083,18856,19323,20374,20515,20508,20236,19617,19890,19800,19103,19467,19338,18864,20393,19136,19219,20182,19151}
        cases=[c for name in ('qwen_v62_new40.json','qwen_v7_new30.json') for c in json.loads((Path('tests/fixtures')/name).read_text())['cases'] if c['id'] in ids]
        self.assertEqual(len(cases),39)
        for c in cases:
            with self.subTest(id=c['id']):self.assertTrue(safe_score(c,infer(c,offline=True)))
    def test_recovered_live_regressions_and_sequence(self):
        from pathlib import Path
        from scripts.qwen_v4_benchmark import safe_score
        cases={c['id']:c for c in json.loads(Path('tests/fixtures/qwen_v7_new30.json').read_text())['cases']}
        for i in (19911,20088,20021):
            with self.subTest(id=i):
                r=infer(cases[i],offline=True)
                self.assertTrue(safe_score(cases[i],r),r)
                self.assertFalse(r['accepted_for_application'])
        self.assertIn('в той же последовательности',infer(cases[20021],offline=True)['explicit_constraints'])
