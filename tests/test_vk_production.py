"""Deployment acceptance: production adapter, identity, atomicity and real cache."""
import copy
import json
import unittest
from datetime import date
from pathlib import Path
from scripts.engine import apply_changes
from scripts.vk_production import apply_verified_changes
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson,post

ROOT=Path(__file__).resolve().parent.parent

def row(day,time,id,teacher='Доц. И.А. Нидерман',**extra):
    return dict(lesson(day,time,teacher),id=id,**extra)
def bulletin(text,ident=999,**extra):
    return dict(post(text),id=ident,**extra)

class ProductionSafetyTests(unittest.TestCase):
    def assert_rejected(self,entries,p):
        before=copy.deepcopy(entries)
        result,notices,applied=apply_verified_changes(entries,[p])
        self.assertEqual(entries,before)
        self.assertEqual(result,sorted(before,key=lambda e:(e['date'],e['time'],e['subject'])))
        self.assertFalse(applied)
        self.assertEqual(len(notices),1,notices)
        self.assertEqual(notices[0]['status'],'review')

    def test_real_cache_legacy_equivalence(self):
        base=json.loads((ROOT/'tests/vk_production_baseline.json').read_text(encoding='utf-8'))
        posts=base['posts']
        periods=[tuple(map(date.fromisoformat,p)) for p in base['semester']['periods']]
        old,old_notices,old_applied=apply_changes(base['entries'],posts,periods)
        archive=json.loads((ROOT/'tests/autumn_2026.json').read_text(encoding='utf-8'))
        new,notices,applied=apply_verified_changes(base['entries'],posts,periods,previous_base=archive['entries'])
        self.assertEqual(new,old)
        self.assertEqual(set(applied),set(old_applied))
        self.assertEqual({n['post_id'] for n in notices},{n['post_id'] for n in old_notices})
        self.assertEqual(len({x['id'] for x in new}),len(new))
        print('PRODUCTION_REAL_CACHE',json.dumps({'lessons':len(new),'applied':applied,'review':[{'id':n['post_id'],'reason':n['reason']} for n in notices],'same_schedule':True},ensure_ascii=False))

    def test_destination_match_alone_is_not_proof(self):
        p=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        self.assert_rejected([row('2026-11-27','18:40','new')],p)

    def test_previous_excel_confirms_reflected_transfer(self):
        p=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        previous=[row('2026-12-11','20:10','old')]
        current=[row('2026-11-27','18:40','new')]
        result,notices,applied=apply_verified_changes(current,[p],previous_base=previous)
        self.assertFalse(notices)
        self.assertEqual(len(applied),1)
        self.assertEqual(result[0]['id'],'new')
        self.assertEqual(result[0]['previous_date'],'2026-12-11')
        self.assertEqual(result[0]['previous_time'],'20:10')
        # The next refresh can rely on the exact previously published record.
        again,notices,applied2=apply_verified_changes(current,[p],previous_base=current,previous_schedule=result)
        self.assertEqual(result,again)
        self.assertEqual(applied,applied2)
        self.assertFalse(notices)

    def test_previous_excel_different_subject_does_not_confirm(self):
        p=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        previous=[row('2026-12-11','20:10','old')]
        current=[{**row('2026-11-27','18:40','new'),'subject':'Другой предмет'}]
        result,notices,applied=apply_verified_changes(current,[p],previous_base=previous)
        self.assertEqual(result,current)
        self.assertFalse(applied)
        self.assertEqual(len(notices),1)

    def test_preexisting_destination_is_not_proof(self):
        p=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        current=[row('2026-11-27','18:40','new')]
        previous=[*current,row('2026-12-11','20:10','old')]
        result,notices,applied=apply_verified_changes(current,[p],previous_base=previous)
        self.assertEqual(result,current)
        self.assertFalse(applied)
        self.assertEqual(len(notices),1)

    def test_previous_publication_for_different_post_is_not_proof(self):
        p=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        current=[row('2026-11-27','18:40','new')]
        previous=[dict(current[0],changed=True,previous_date='2026-12-11',
                       previous_time='20:10',change_url='https://vk.com/wall-70091881_100')]
        result,notices,applied=apply_verified_changes(current,[p],previous_schedule=previous)
        self.assertEqual(result,current)
        self.assertFalse(applied)
        self.assertEqual(len(notices),1)

    def test_journal_tracks_sequential_transfers(self):
        entries=[row('2026-12-11','20:10','a')]
        first=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.',ident=100)
        second=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VII пары 27.11 на VI пару 27.11.',ident=101)
        journal=[]
        result,notices,applied=apply_verified_changes(entries,[second,first],journal=journal)
        self.assertFalse(notices)
        self.assertEqual(len(applied),2)
        self.assertEqual([e['post_id'] for e in journal],[100,101])
        self.assertEqual([e['lesson_id'] for e in journal],['a','a'])
        self.assertEqual(journal[0]['after'],journal[1]['before'])
        self.assertEqual(result[0]['time'],'17:10')
        again=[]
        apply_verified_changes(entries,[first,second],journal=again)
        self.assertEqual(journal,again)

    def test_journal_excludes_rejected_and_superseded_posts(self):
        entries=[row('2026-12-11','20:10','a')]
        first=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VI пару 27.11.',ident=100)
        edited=dict(first,edited=1,text='#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        rejected=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на V пару 27.11.',ident=101)
        journal=[]
        result,notices,applied=apply_verified_changes(entries,[first,edited,rejected],journal=journal)
        self.assertEqual(len(journal),1)
        self.assertEqual(journal[0]['edited_at'],1)
        self.assertEqual(journal[0]['after']['time'],'18:40')
        self.assertEqual(len(notices),1)

    def test_duplicate_and_edited_bulletins(self):
        entries=[row('2026-12-11','20:10','a')]
        first=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VI пару 27.11.')
        edited=dict(first,edited=1,text='#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        result,notices,applied=apply_verified_changes(entries,[first,edited,first,edited])
        self.assertEqual(len(applied),1)
        self.assertFalse(notices)
        self.assertEqual((result[0]['id'],result[0]['date'],result[0]['time']),('a','2026-11-27','18:40'))

    def test_atomic_multiple_operations(self):
        entries=[row('2026-12-11','20:10','a')]
        p=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.\n#ИОЗ_231 — занятие доц. Несуществующего перенесено с VIII пары 11.12 на V пару 27.11.')
        self.assert_rejected(entries,p)

    def test_wrong_group_ignored(self):
        entries=[row('2026-12-11','20:10','a')]
        p=bulletin('#ИОЗ_232 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        self.assertEqual(apply_verified_changes(entries,[p]),(entries,[],[]))

    def test_subgroup_blocked(self):
        self.assert_rejected([row('2026-12-11','20:10','a')],bulletin('#ИОЗ_231, подгруппа 2 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.'))

    def test_unknown_source_owner(self):
        p=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.',owner_id=-1)
        self.assert_rejected([row('2026-12-11','20:10','a')],p)

    def test_bad_date(self):
        self.assert_rejected([row('2026-11-27','20:10','a')],bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 31.11 на VII пару 27.11.'))

    def test_attachment_blocked(self):
        p=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.',attachments=[{'type':'photo'}])
        self.assert_rejected([row('2026-12-11','20:10','a')],p)

    def test_parallel_destination_blocked(self):
        entries=[row('2026-11-27','18:40','a'),row('2026-11-27','18:40','b','Доц. А.Ю. Челнокова')]
        self.assert_rejected(entries,bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.'))

    def test_same_subject_at_destination_is_not_automatically_merged(self):
        entries=[row('2026-12-11','20:10','a'),row('2026-11-27','18:40','b')]
        p=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        self.assert_rejected(entries,p)
        _,notices,_=apply_verified_changes(entries,[p])
        self.assertIn('Совпадающее занятие уже есть в Excel',notices[0]['reason'])

    def test_retained_post_replays_same_transfer(self):
        from scripts.vk_source import sync_history, active_posts
        periods=[(date(2026,9,1),date(2026,12,30))]
        entries=[row('2026-12-11','20:10','a')]
        p=bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        expected,_,applied=apply_verified_changes(entries,[p],periods)
        history,warnings=sync_history([p],[],lambda _:[],periods,applied_links=applied)
        actual,notices,replayed=apply_verified_changes(entries,active_posts(history,periods),periods)
        self.assertEqual(actual,expected)
        self.assertEqual(replayed,applied)
        self.assertFalse(notices)
        self.assertTrue(warnings)

    def test_unknown_partial_cancel(self):
        self.assert_rejected([row('2026-11-27','18:40','a')],bulletin('#ИОЗ_231 — занятие на VII паре 27.11 отменено.'))

    def test_explicit_all_day_cancel(self):
        entries=[row('2026-11-27','18:40','a'),row('2026-11-27','20:10','b','Доц. А.Ю. Челнокова'),row('2026-12-11','20:10','c')]
        result,notices,applied=apply_verified_changes(entries,[bulletin('#ИОЗ_231 — все занятия 27.11 отменены.')])
        self.assertFalse(notices)
        self.assertEqual(len(applied),1)
        self.assertEqual({e['id'] for e in result if e.get('cancelled')},{'a','b'})

    def test_exception_not_broad_cancel(self):
        entries=[row('2026-11-27','18:40','a'),row('2026-11-27','20:10','b')]
        self.assert_rejected(entries,bulletin('#ИОЗ_231 — все занятия 27.11 отменены, кроме VIII пары.'))

    def test_singular_cancel_not_multiple(self):
        entries=[row('2026-11-27','18:40','a'),row('2026-11-27','20:10','b')]
        self.assert_rejected(entries,bulletin('#ИОЗ_231 — занятие доц. Нидерман 27.11 отменено.'))

    def test_inline_other_group_not_merged(self):
        entries=[row('2026-11-27','18:40','a')]
        self.assert_rejected(entries,bulletin('#ИОЗ_231 — занятие доц. Нидерман 27.11 отменено #ИОЗ_232 — все занятия отменены.'))

    def test_unverified_time(self):
        self.assert_rejected([row('2026-12-11','20:10','a')],bulletin('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на 03:00 27.11.'))

if __name__=='__main__':unittest.main()
