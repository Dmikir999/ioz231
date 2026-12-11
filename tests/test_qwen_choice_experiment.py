import json
import unittest
from pathlib import Path
from scripts.qwen_choice_experiment import alternative, score, validate_choice

class ChoiceExperimentTests(unittest.TestCase):
    def test_choice_rejects_unknown(self):
        for value in ({'choice':'C'}, {'choice':True}, {'choice':'A','extra':1}, []):
            with self.assertRaises(ValueError):
                validate_choice(value, ['A','B','REVIEW'])
        self.assertEqual(validate_choice({'choice':'B'}, ['A','B']), 'B')

    def test_negative_control_no_candidate(self):
        self.assertIsNone(alternative({'text':'С расписанием можно ознакомиться по ссылке.'}))

    def test_unlisted_group_rejected(self):
        text='#ИОЗ_231, #ИОЗ_232 — занятие\n\nЗанятия перенесены с 01.01 на 02.01 - I пары с группой ИОЗ-231, II пары с группой ИОЗ-999, ауд. 3304.'
        self.assertIsNone(alternative({'text':text}))

    def test_model_failure_does_not_replace_baseline(self):
        cases=json.loads(Path('tests/qwen_relation_development.json').read_text())['cases']
        def fail(*args): raise RuntimeError('offline')
        for c in cases:
            row=score(c,fail)
            self.assertEqual(row['baseline_exact'],row['hybrid_exact'])
