"""Labeled VK wording cases, including counterfactual group isolation."""
import json
from pathlib import Path
import unittest

from scripts import domain
from scripts.vk_bulk_audit import group_variants, evaluate
from scripts.vk_language import parse_post
from scripts.vk_production import apply_verified_changes
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


POSTS={row['id']:row for row in json.loads(
    Path(__file__).with_name('vk_bulk_regressions.json').read_text(encoding='utf-8'))['posts']}


def operations(post_id):
    return parse_post(POSTS[post_id])['operations']


class BulkBulletinTests(unittest.TestCase):
    def test_subgroup_scope_keeps_two_distinct_slots(self):
        ops=operations(20409)
        self.assertEqual([(o['type'],o['subgroup'],o['teachers'],o['destination_date'],o['destination_pairs']) for o in ops],[
            ('restriction','подгруппа 2',['Пыхтиной'],'2026-11-20',[2]),
            ('restriction','подгруппа 1',['Пыхтиной'],'2026-11-20',[3]),
        ])
        _,mapped=next(group_variants(POSTS[20409]))
        base=[lesson('2026-11-20','18:40','Ст. пр. Пыхтина')]
        result,report=reconcile(base,mapped)
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_multi_day_instead_preserves_date_to_pair_evidence(self):
        op,=operations(20340)
        self.assertEqual((op['source_date'],op['source_pairs'],op['subgroup'],op['rooms']),
                         ('2026-10-20',[],'подгруппа 3',['3503']))
        self.assertEqual(op['destination_assignments'],[
            {'date':'2026-12-15','pairs':[4]}, {'date':'2026-12-02','pairs':[4]},
        ])

    def test_multi_source_keeps_explicit_dates(self):
        matching=[x for x in operations(20404) if x['teachers']==['Пустовит']]
        op,=matching
        self.assertEqual(op['source_assignments'],[
            {'date':'2026-11-11','pairs':[2]}, {'date':'2026-12-19','pairs':[1]},
        ])

    def test_compound_name_not_truncated(self):
        op,=operations(20436)
        self.assertEqual(op['teachers'],['Санчес Милагрос'])
        text='#ИОЗ_231 — занятие доц. Санчес Милагрос переносится с VIII пары 11.12 на VII пару 27.11.'
        base=[lesson('2026-12-11','20:10','Доц. Санчес Милагрос')]
        result,report=reconcile(base,post(text))
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(result[0]['time'],'18:40')
        result,report=reconcile([dict(base[0],teacher='Доц. Гарсиа Милагрос')],post(text))
        self.assertEqual(report['status'],'review')

    def test_subject_grid_preserves_subject_group_slot_and_unassigned_rooms(self):
        parsed=parse_post(POSTS[20475])
        self.assertEqual(parsed['unparsed'],[])
        self.assertTrue(parsed['requires_review'])
        expected=[
            ('ИОЗ-251',1,'Наша страна в XIX в.'),
            ('ИОЗ-252',1,'Великие книги'),
            ('ИОЗ-251',2,'Великие книги'),
            ('ИОЗ-252',2,'Наша страна в XIX в.'),
        ]
        self.assertEqual([(o['groups'][0],o['destination_pairs'][0],o['subject_evidence'][0])
                          for o in parsed['operations']],expected)
        for op in parsed['operations']:
            self.assertEqual((op['source_date'],op['destination_date']),('2026-12-15','2026-12-09'))
            self.assertEqual((op['teachers'],op['rooms']),([],[]))
            self.assertEqual(op['room_by_teacher'],[
                {'teacher':'Васильев','room':'3604'},{'teacher':'Казенина','room':'3603'},
            ])
        for original,mapped in group_variants(POSTS[20475]):
            actual=parse_post(mapped)['operations']
            self.assertEqual([(o['destination_pairs'][0],o['subject_evidence'][0]) for o in actual if o['groups']==[domain.GROUP]],
                             [(slot,subject) for group,slot,subject in expected if group==original])

    def test_group_variants_keep_other_group_and_subgroup(self):
        key,mapped=next(group_variants(POSTS[20465]))
        self.assertEqual(key,'ИОЗ-232')
        self.assertEqual([(o['groups'],o['teachers']) for o in parse_post(mapped)['operations']],[
            (['ИОЗ-232'],['Нидерман']),(['ИОЗ-231'],['Водолазова']),
        ])
        _,mapped=next(group_variants(POSTS[20477]))
        self.assertEqual(parse_post(mapped)['operations'][0]['groups'],['ИОЗ-231.1'])

    def test_exact_target_spelling_without_scope_broadening(self):
        body='занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.'
        base=[lesson('2026-12-11','20:10')]
        for title in ('ИОЗ‑231:','❗ #И0З_231 —','ИОЗ231\n','#ИОЗ_231\n','ИОЗ − 231 —','ИО\u200bЗ‑231 —'):
            _,report=reconcile(base,post(title+' '+body))
            self.assertEqual(report['status'],'applicable',title)
        for title in ('ИОЗ‑231.2:','ИОЗ‑2310:','ИОЗ‑231М:','ИОЗ‑23:','ИОЗ‑231, подгруппа 2:'):
            result,report=reconcile(base,post(title+' '+body))
            self.assertNotEqual(report['status'],'applicable',title)
            self.assertEqual(result,base)

    def test_reference_not_replacement(self):
        for post_id in (19869,19963,19965,20459):
            self.assertEqual([o['type'] for o in operations(post_id)],['reference'])
            p=POSTS[post_id]
            if not domain._target(p['text']):
                _,p=next(group_variants(p))
            result,report=reconcile([],p)
            self.assertEqual(report['status'],'irrelevant')
            self.assertEqual(result,[])
        self.assertEqual([o['type'] for o in operations(19861)],['notice'])

    def test_confirmation_does_not_overwrite_prior_change(self):
        text='#ИОЗ_231 — занятие доц. Нидерман пройдёт 27.11 на VII паре'
        row=dict(lesson('2026-11-27','18:40'),id='id',changed=True,change_url='another-post')
        for suffix in ('.',', ауд. 3406.'):
            outcomes={}
            rows,notices,applied=apply_verified_changes([row],[post(text+suffix)],outcomes=outcomes)
            self.assertEqual((rows,notices,applied),([row],[],[]))
            self.assertEqual(list(outcomes.values()),['confirmed'])
        rows,_,applied=apply_verified_changes([row],[post(text+', ауд. 3205.')])
        self.assertEqual(rows[0]['room'],'3205')
        self.assertEqual(len(applied),1)

    def test_remapped_real_transfer_applies_to_one_identified_lesson(self):
        _,mapped=next(group_variants(POSTS[20465]))
        rows=[dict(lesson('2026-12-11','20:10','Ст. пр. Водолазов'),id='target'),
              dict(lesson('2026-12-11','18:40'),id='other')]
        after,notices,applied=apply_verified_changes(rows,[mapped])
        by_id={row['id']:row for row in after}
        self.assertEqual(len(applied),1)
        self.assertEqual(notices,[])
        self.assertEqual(by_id['other'],rows[1])
        self.assertEqual(by_id['target']['date'],'2026-11-27')
        self.assertEqual(by_id['target']['previous_date'],'2026-12-11')

    def test_general_excel_correction_remains_review_only(self):
        from datetime import date
        from scripts.vk_source import sync_history
        p=post('В расписание внесены корректировки. Просьба всем студентам проверить таблицу.')
        history,_=sync_history([], [p], lambda _:[], [(date(2026,9,1),date(2026,12,31))])
        self.assertEqual(len(history),1)
        self.assertEqual(history[0]['state'],'scope_review')

    def test_corpus_replays_originals_and_counts_variants_without_mutating_excel(self):
        row=dict(lesson('2026-11-27','18:40'),id='id')
        base={'entries':[row],'semester':{'periods':[['2026-09-01','2026-12-31']]}}
        report=evaluate(base,POSTS.values())
        self.assertEqual(report['posts'],22)
        self.assertGreater(report['posts_with_counterfactuals'],15)
        self.assertFalse(any(c['status']=='applied' for r in report['rows'] for c in r['variants']))
        self.assertEqual(base['entries'],[row])
