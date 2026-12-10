"""Four regressions identified by a frozen, manually labeled archive sample."""
import json
from pathlib import Path
import unittest
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from scripts.vk_text_benchmark import FIELDS, EXTRA_FIELDS, canonical, evaluate
from tests.test_vk_reconcile import lesson, post

POSTS = {p['id']: p for p in json.loads((Path(__file__).parent/'fixtures'/'vk_archive_iteration_08.json').read_text())}

class ArchiveIteration08(unittest.TestCase):
    def test_real_instead_preserves_date_before_instead(self):
        op, = parse_post(POSTS[19882])['operations']
        self.assertEqual((op['source_date'],op['destination_date'],op['rooms']),('2026-04-21','2026-06-09',['3407']))
        self.assertFalse(op['destination_pairs'])

    def test_date_only_transfer_uses_both_dates_without_inventing_slots(self):
        p=post('#ИОЗ_231 — в пятницу 27.11 вместо 11.12 занятия доц. Нидерман пройдут в ауд. 3205.')
        base=[lesson('2026-12-11','20:10')]
        updated,report=reconcile(base,p)
        self.assertEqual(report['status'],'review',report)
        self.assertEqual(updated,base)
        op,=parse_post(p)['operations']
        self.assertEqual((op['source_date'],op['destination_date']),('2026-12-11','2026-11-27'))
        self.assertFalse(op['destination_pairs'])

    def test_real_respective_slots_keep_separate_teachers(self):
        ops=parse_post(POSTS[20292])['operations']
        self.assertEqual([(o['teachers'],o['destination_pairs']) for o in ops], [(['Набокиной'],[1,3]),(['Масловой'],[2]),(['Водолазова'],[3])])
        self.assertTrue(all(not o['destination_date'] for o in ops))
        self.assertTrue(all(not o['rooms'] for o in ops[1:]))

    def test_undated_respective_slots_never_mutate(self):
        p=post('#ИОЗ_231 — занятия доц. Нидерман и ст.пр. Водолазова пройдут на VII и VIII парах соответственно в своих аудиториях.')
        base=[lesson('2026-11-27','18:40'),lesson('2026-11-27','20:10','Ст.пр. Водолазов')]
        updated,report=reconcile(base,p)
        self.assertEqual(report['status'],'review',report)
        self.assertEqual(updated,base)

    def test_real_finite_room_dates(self):
        r=parse_post(POSTS[20501])
        self.assertFalse(r['unparsed'])
        self.assertEqual([(o['source_date'],o['rooms']) for o in r['operations']],[('2026-12-08',['3213']),('2026-12-22',['3213'])])

    def test_finite_room_dates_are_atomic_and_scoped(self):
        p=post('#ИОЗ_231 — занятия доц. Нидерман в пятницы 27.11 и 04.12 пройдут в ауд. 3205.')
        base=[lesson('2026-11-27','18:40'),lesson('2026-12-04','20:10'),lesson('2026-12-11','20:10'),lesson('2026-12-04','18:40','Доц. Челнокова')]
        updated,report=reconcile(base,p)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual([x['room'] for x in updated],['3205','3205','3406','3406'])
        for variant in ('занятия доц. Нидерман в пятницы 27.11 и 05.12 пройдут в ауд. 3205.',
                        'занятия доц. Нидерман в пятницы 27.11 или 04.12 пройдут в ауд. 3205.',
                        'занятия доц. Нидерман в пятницы 27.11 и 04.12 пройдут в ауд. 3205, если будет свободна.',
                        'занятия доц. Нидерман в пятницы 27.11 и 04.12 пройдут в ауд. 3205, кроме VIII пары.'):
            updated,report=reconcile(base,dict(p,text='#ИОЗ_231 — '+variant))
            self.assertEqual(report['status'],'review',report)
            self.assertEqual(updated,base)
        updated,report=reconcile(base[:1],p)
        self.assertEqual(report['status'],'review',report)
        self.assertEqual(updated,base[:1])

    def test_real_unqualified_day_cancellation(self):
        op,=parse_post(POSTS[20511])['operations']
        self.assertEqual((op['type'],op['source_date'],op['all_day']),('cancel','2026-12-09',True))
        self.assertFalse(op['flags'])

    def test_unqualified_day_cancellation_applies_only_that_day(self):
        p=post('#ИОЗ_231 — завтра, в пятницу 27.11, занятий не будет. О восстановлении сообщим позже.')
        base=[lesson('2026-11-27','18:40'),lesson('2026-11-27','20:10','Доц. Челнокова'),lesson('2026-12-04','18:40')]
        rows,report=reconcile(base,p)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual([bool(x.get('cancelled')) for x in rows],[True,True,False])
        for variant in ('завтра, в субботу 27.11, занятий не будет.',
                        'завтра, в пятницу 27.11, занятий не будет, кроме VII пары.',
                        'возможно завтра занятий не будет.',
                        'завтра занятий не будет до VIII пары.',
                        'завтра «Лекция» занятий не будет.',
                        'завтра занятия не будет.',
                        'завтра занятий не будет в ауд. 3205.'):
            with self.subTest(variant=variant):
                rows,report=reconcile(base,dict(p,text='#ИОЗ_231 — '+variant))
                self.assertEqual(report['status'],'review',report)
                self.assertEqual(rows,base)
        rows,report=reconcile(base,dict(p,edited=p['date']+86400))
        self.assertEqual(report['status'],'review',report)
        self.assertEqual(rows,base)

    def test_extended_benchmark_distinguishes_semantic_fields(self):
        op,=parse_post(POSTS[20511])['operations']
        self.assertEqual(canonical(op),canonical(dict(op,all_day=False)))
        self.assertNotEqual(canonical(op,FIELDS+EXTRA_FIELDS),canonical(dict(op,all_day=False),FIELDS+EXTRA_FIELDS))
        for field,value in [('kind','exam'),('source_times',['11:00']),('subject_evidence',['Философия']),('old_value','3405')]:
            self.assertNotEqual(canonical(op,FIELDS+EXTRA_FIELDS),canonical(dict(op,**{field:value}),FIELDS+EXTRA_FIELDS))

    def test_extended_benchmark_rejects_missing_required_fields(self):
        with self.assertRaises(KeyError):
            canonical({},FIELDS+EXTRA_FIELDS)
