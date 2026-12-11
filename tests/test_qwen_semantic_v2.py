import unittest
from scripts.qwen_semantic_v2 import canonical,score,retrieve
import json
from pathlib import Path
class SemanticV2Tests(unittest.TestCase):
    def setUp(self):
        self.p={'id':1,'date':1715000511,'text':'#ИОЗ_231 занятия доц. Козловой перенесены с 07.05 VI пара на 04.06 V пара'}
        self.op={'тип':'перенос','группы':['ИОЗ-231'],'преподаватели':['Козловой'],'старые даты':['07.05'],'новые даты':['04.06'],'старые пары':[6],'новые пары':[5]}
        self.expected={'статус':'изменение','операции':[self.op]}
    def exact(self,answer):
        return score(self.p,self.expected,{'finish_reason':'stop','reply':json.dumps(answer)})
    def test_literal_normalization(self):
        self.assertTrue(self.exact({'статус':'изменение','операции':[dict(self.op,группы=['#ИОЗ_231'],преподаватели=['Козлова'])]}))
    def test_missing_and_reversed_pairs(self):
        for op in [dict(self.op,**{'старые пары':[]}),dict(self.op,**{'старые пары':[5],'новые пары':[6]})]:
            self.assertFalse(self.exact({'статус':'изменение','операции':[op]}))
    def test_missing_operation(self):
        self.assertFalse(self.exact({'статус':'нет замены','операции':[]}))
    def test_no_change_differs_from_unspecified(self):
        self.assertNotEqual(canonical({'статус':'нет замены','операции':[]},self.p),canonical({'статус':'неуточненное изменение','операции':[]},self.p))
    def test_subgroup_scope(self):
        self.assertFalse(self.exact({'статус':'изменение','операции':[dict(self.op,подгруппы=['2'])]}))
    def test_duplicate_and_invalid_values(self):
        with self.assertRaises(ValueError):canonical({'статус':'изменение','операции':[dict(self.op,**{'новые пары':[5,5]})]},self.p)
    def test_truncation(self):
        self.assertFalse(score(self.p,self.expected,{'finish_reason':'length','reply':json.dumps(self.expected)}))
    def test_wrong_teacher_room_relation(self):
        a=dict(self.op,аудитории=['3307'])
        b=dict(self.op,преподаватели=['Петровой'],аудитории=['3308'])
        expected={'статус':'изменение','операции':[a,b]}
        wrong={'статус':'изменение','операции':[dict(a,аудитории=['3308']),dict(b,аудитории=['3307'])]}
        self.assertFalse(score(self.p,expected,{'finish_reason':'stop','reply':json.dumps(wrong)}))
    def test_chronological_retrieval(self):
        rows=[dict(self.p,id=2,date=self.p['date']-100,text='иная публикация'),dict(self.p,id=3,date=self.p['date']+1,text='будущее'),dict(self.p,id=4,date=self.p['date']-100,edited=self.p['date']+1,text='изменено позднее'),dict(self.p,id=5,date=self.p['date']-100)]
        self.assertEqual([x['id'] for x in retrieve(self.p,rows)],[2])
    def test_fixtures(self):
        cases=json.loads(Path('tests/fixtures/qwen_dev50_2024.json').read_text())['cases']
        library=json.loads(Path('tests/fixtures/qwen_library_v2.json').read_text())['examples']
        self.assertEqual(len(cases),50)
        self.assertEqual(len({c['id'] for c in cases}),50)
        self.assertFalse({c['id'] for c in cases}&{e['id'] for e in library})
        for c in cases+library:
            if not c.get('unsupported'):canonical(c['expected'],c)
