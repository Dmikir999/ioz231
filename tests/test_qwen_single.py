import json,unittest
from pathlib import Path
from scripts.qwen_single import select_examples,context_rows,normalize_candidate,analyze
from scripts.qwen_diagnostics import project_expected

class SingleQwenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases=json.loads(Path('tests/qwen_relation_development.json').read_text())['cases']
        cls.case=next(c for c in cls.cases if c['post']['id']==20505)
        cls.post=cls.case['post']
        cls.answer={'операции':project_expected(cls.case['expected'])}
        cls.examples=json.loads(Path('tests/fixtures/qwen_rag_examples.json').read_text())['examples']
        cls.snapshot=json.loads(Path('tests/fixtures/qwen_context_20261127.json').read_text())
    def test_examples_precede_post(self):
        chosen=select_examples(self.post,self.examples+[dict(self.post,operations=[])])
        self.assertEqual(len(chosen),2)
        self.assertTrue(all(max(e['date'],e.get('edited',0))<self.post['date'] for e in chosen))
        self.assertNotIn(self.post['id'],[e['id'] for e in chosen])
    def test_historical_context(self):
        rows=context_rows(self.post,[self.snapshot])
        self.assertEqual(len(rows),4)
        self.assertEqual({r['date'] for r in rows},{'2026-12-08'})
        self.assertEqual({r['group'] for r in rows},{'ИОЗ-231'})
        self.assertEqual(context_rows(self.post,[dict(self.snapshot,imported_at='2026-12-31T12:00:00+03:00')]),[])
    def test_normalize_and_reject_hallucination(self):
        result=normalize_candidate(self.post,self.answer)
        self.assertEqual(result[0]['дата'],'2026-12-08')
        for field,value in [('аудитория','9999'),('группы',['ИОЗ-999']),('пары',[8]),('дата','09.12'),('преподаватели',['Ивановой'])]:
            answer={'операции':[dict(self.answer['операции'][0],**{field:value})]}
            with self.assertRaises(ValueError):normalize_candidate(self.post,answer)
    def test_no_application_even_for_valid_candidate(self):
        def generate(*args,**kw):return {'reply':self.answer}
        result=analyze(self.post,self.examples,[self.snapshot],generate=generate)
        self.assertIsNotNone(result['candidate'],result['error'])
        self.assertFalse(result['accepted_for_application'])
    def test_offline_preserves_shadow_fallback(self):
        def generate(*args,**kw):raise OSError('offline')
        result=analyze(self.post,self.examples,[],generate=generate)
        self.assertIsNone(result['candidate'])
        self.assertFalse(result['accepted_for_application'])
        self.assertIn('offline',result['error'])
