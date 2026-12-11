"""Frozen real cases, independently labeled where the evidence suffices."""
import json
import unittest
from datetime import date
from pathlib import Path
from scripts.group_context import GroupContext
from scripts.vk_context_audit import evaluate

class RealGroupAuditTests(unittest.TestCase):
    def test_exact_effects_and_unknowns_are_not_credited(self):
        fixture=json.loads((Path(__file__).parent/'fixtures'/'vk_multigroup_real_20261211.json').read_text(encoding='utf-8'))
        for case in fixture['cases']:
            with self.subTest(group=case['group']):
                context=GroupContext(case['group'],{int(n):tuple(v) for n,v in case['pairs'].items()})
                periods=[tuple(map(date.fromisoformat,p)) for p in case['periods']]
                peer=fixture['peer']['entries'] if case['group']=='ИОЗ-232' else []
                report=evaluate(case['entries'],case['posts'],periods,context=context,neighbor=peer,expected=case['expected'])
                q=report['exact_quality']['counts']
                positives=sum(isinstance(v,list) and bool(v) for v in case['expected'].values())
                unknown=sum(v is None for v in case['expected'].values())
                self.assertEqual(q['positive_posts'],positives)
                self.assertEqual(q['correct_posts'],positives)
                self.assertEqual(q['unknown_posts'],unknown)
                self.assertEqual(q['unknown_automatic_posts'],0)
                self.assertEqual(q['incorrect_automatic_posts'],0)
                self.assertEqual(q['unlabeled_automatic_posts'],0)
                self.assertEqual(q['extra_effects'],0)
                self.assertEqual(q['missing_effects'],0)
                self.assertTrue(all(effect['group']==case['group'] for row in report['rows'] for effect in row['changes']))
                print('GROUP_REAL_AUDIT',case['group'],json.dumps(q,ensure_ascii=False,sort_keys=True))
