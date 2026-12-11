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

    def test_exact_semantic_scope_of_real_bulletins(self):
        # Independent transcription of the written instructions; no Excel
        # inference, no source slot invented, no subgroup promoted to group.
        from scripts.vk_language import parse_post
        def op(kind, teacher, source=None, dest=None, before=(), after=(), rooms=(), subgroup=None, lesson_kind=None):
            return (kind, teacher.casefold(), source, dest, tuple(before), tuple(after), tuple(rooms), subgroup, lesson_kind)
        nov3, nov9 = '2026-11-03', '2026-11-09'
        common = op('transfer','Челноковой',nov3,nov9,after=(6,),rooms=('3207',),lesson_kind='lecture')
        expected={
            ('ИОЗ-232',20383): [common],
            ('ИОЗ-232',20384): [
                op('transfer','Челноковой',nov3,nov9,after=(7,8),rooms=('3509',),lesson_kind='practice'),
                op('transfer','Черненькой',nov3,nov9,after=(7,8),rooms=('3506',),lesson_kind='practice')],
            ('ИОЗ-232',20417): [op('room','Шенер','2026-11-12',rooms=('3407',))],
            ('ИОЗ-232',20465): [op('transfer','Водолазова','2026-12-11','2026-11-27',(8,),(8,))],
            ('ИОЗ-232',20514): [
                op('transfer','Челноковой','2026-12-29','2026-12-22',after=(7,)),
                op('transfer','Черненькой','2026-12-29','2026-12-22',after=(8,))],
            ('ИЯЗ-231',20382): [
                op('transfer','Шаповала',nov3,'2026-12-10',after=(7,8),rooms=('3406',)),
                op('transfer','Корчагиной',nov9,'2026-12-21',after=(5,),rooms=('3406',)),
                op('cancel','Леонтьевой',nov3)],
            ('ИЯЗ-231',20383): [common],
            ('ИЯЗ-231',20397): [op('scheduled','Леонтьевой',dest='2026-12-01',after=(5,),rooms=('3303',),subgroup='подгруппа 1')],
        }
        fixture=json.loads((Path(__file__).parent/'fixtures'/'vk_multigroup_real_20261211.json').read_text(encoding='utf-8'))
        checked=set()
        for case in fixture['cases']:
            group=case['group']
            context=GroupContext(group,{int(n):tuple(v) for n,v in case['pairs'].items()})
            for post in case['posts']:
                key=(group,post['id'])
                with self.subTest(group=group,post=post['id']):
                    parsed=parse_post(post)
                    self.assertFalse([x for x in parsed['unparsed'] if not x.get('groups') or context.includes(x['groups'])])
                    actual=[]
                    for item in parsed['operations']:
                        if not context.includes(item['groups']):
                            continue
                        self.assertEqual(len(item['teachers']),1)
                        actual.append(op(item['type'],item['teachers'][0],item['source_date'],item['destination_date'],
                                         item['source_pairs'],item['destination_pairs'],item['rooms'],item.get('subgroup'),item.get('kind')))
                    self.assertCountEqual(actual,expected[key])
                    checked.add(key)
        self.assertEqual(checked,set(expected))
        print('GROUP_SEMANTIC_REGRESSION',len(checked),'of',len(expected),'group/publication cases')
