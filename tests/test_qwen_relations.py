import json
import unittest
from pathlib import Path
from scripts.qwen_relations import inventory,decode
from scripts.qwen_relation_benchmark import score,summarize

CASES=json.loads(Path('tests/qwen_relation_development.json').read_text())['cases']

class RelationTests(unittest.TestCase):
    def test_inventory_contains_every_manual_fact(self):
        for case in CASES:
            with self.subTest(id=case['post']['id']):
                facts=inventory(case['post'])
                for op in case['expected']:
                    for key,f in [('groups','groups'),('teachers','teachers'),('source_dates','dates'),
                        ('destination_dates','dates'),('source_pairs','pairs'),('destination_pairs','pairs'),
                        ('rooms','rooms'),('subgroups','subgroups')]:
                        self.assertFalse(set(op[key])-set(facts[f]),(key,op,facts))
    def test_reject_out_of_range(self):
        facts=inventory(CASES[0]['post'])
        raw={'review':False,'operations':[dict(t='scheduled',k='',g=[999],n=[],s=[],d=[0],p=[],q=[],r=[],u=[])]}
        with self.assertRaises(ValueError): decode(facts,raw)
    def test_negative_control(self):
        row=score(CASES[-1],lambda p,f:{'review':False,'operations':[]})
        self.assertTrue(row['ai_exact'])
    def test_metric_detects_regression(self):
        r=summarize([dict(baseline_exact=True,ai_exact=False,hybrid_exact=False,improved=False,regressed=True,selected_ai=True)])
        self.assertEqual(r['net_gain'],-1)
