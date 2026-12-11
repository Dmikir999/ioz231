import json,unittest
from pathlib import Path
from unittest.mock import patch
from scripts import qwen_v8 as v8
from scripts import qwen_v71 as v71
from scripts.qwen_v4_benchmark import safe_score

ROOT=Path('tests/fixtures')
def cases(name):return json.loads((ROOT/name).read_text())['cases']

class NarrowTests(unittest.TestCase):
    def test_single_field_and_compound(self):
        a=v71.env('изменение',[{'тип':'назначение','группы':['ИОЗ-231'],'новые пары':[1],'аудитории':['3301']}])
        b=json.loads(json.dumps(a));b['операции'][0]['аудитории']=['3302']
        q=v8.question([a,b])
        self.assertEqual(q['field'],'аудитории')
        self.assertEqual(q['anchor']['новые пары'],[1])
        b['операции'][0]['новые пары']=[2]
        self.assertIsNone(v8.question([a,b]))
    def test_preexisting_deterministic_answers_preserved(self):
        for c in cases('qwen_v62_new40.json')+cases('qwen_v7_new30.json'):
            before=v71.infer(c,offline=True)
            after=v8.infer(c,use_qwen=True,ask_fn=lambda *a:self.fail('unexpected call')) if before['reply'] else v8.infer(c)
            if before['reply']:self.assertEqual(before['reply'],after['reply'],c['id'])
            self.assertFalse(after['accepted_for_application'])
    def test_local_scope(self):
        c=next(c for c in cases('qwen_v7_new30.json') if c['id']==19591)
        r=v8.infer(c)
        self.assertTrue(safe_score(c,r),r)
        self.assertEqual(r['model_calls'],0)
    def test_no_full_parser_fallback(self):
        c=next(c for c in cases('qwen_v7_new30.json') if c['id']==19776)
        r=v8.infer(c,use_qwen=True,ask_fn=lambda *a:self.fail('full inference forbidden'))
        self.assertEqual(r['finish_reason'],'review')
    def test_malformed_model_answer(self):
        c={'id':1,'date':1770000000,'text':'test'}
        a=v71.env('изменение',[{'тип':'назначение','новые пары':[1]}])
        b=v71.env('изменение',[{'тип':'назначение','новые пары':[2]}])
        with patch.object(v8,'plan',return_value=(None,None,[a,b],None,'test')),patch.object(v71,'covered',return_value=True):
            for bad in (None,True,-1,2,'0',{}):
                r=v8.infer(c,use_qwen=True,ask_fn=lambda *args:(bad,{}))
                self.assertEqual(r['finish_reason'],'review')
                self.assertEqual(r['model_calls'],1)
            r=v8.infer(c,use_qwen=True,ask_fn=lambda *args:(1,{}))
            self.assertEqual(json.loads(r['reply']),b)

    def test_role_question_preserves_all_facts(self):
        a=v71.env('изменение',[{'тип':'назначение','группы':['ИОЗ-231'],'новые даты':['2026-12-01'],'новые пары':[1],'аудитории':['3301'],'преподаватели':['Иванова']}])
        b=v71.env('изменение',[{'тип':'аудитория','группы':['ИОЗ-231'],'старые даты':['2026-12-01'],'старые пары':[1],'аудитории':['3301'],'преподаватели':['Иванова']}])
        self.assertEqual(v8.make_question([a,b])['field'],'роль занятия')
        b['операции'][0]['старые пары']=[2]
        self.assertIsNone(v8.make_question([a,b]))
    def test_local_scope_question(self):
        a=v71.env('изменение',[{'тип':'назначение','преподаватели':['Иванова'],'аудитории':['3301']},{'тип':'назначение','преподаватели':['Петрова'],'аудитории':[]}])
        b=json.loads(json.dumps(a));b['операции'][0]['аудитории']=[];b['операции'][1]['аудитории']=['3301']
        self.assertEqual(v8.question([a,b])['field'],'аудитории')
        b['операции'][1]['аудитории']=['3302']
        self.assertIsNone(v8.question([a,b]))
