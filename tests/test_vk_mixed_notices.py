"""An undated announcement cannot broaden a separately stated cancellation."""
import unittest

from scripts.vk_language import parse_post
from scripts.vk_production import apply_verified_changes
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class RecurringCancellationTests(unittest.TestCase):
    def item(self, head='#ИОЗ_231', intro='', when='в понедельник 28.09', ending='не будет'):
        return post(f'{head} — {intro}продлены даты занятий доц. Шаповала и доц. Башиловой '
                    f'по субботам (их занятий {when} {ending}).')

    def base(self):
        rows=[lesson('2026-09-28','18:40','Доц. А.А. Челноков'),
              lesson('2026-09-28','20:10','Доц. А.А. Башилова'),
              lesson('2026-09-28','17:10'),
              lesson('2026-10-03','18:40','Доц. А.А. Челноков')]
        return [dict(e,id=str(i)) for i,e in enumerate(rows)]

    def test_real_post_scopes_preserved_and_no_future_dates_are_invented(self):
        for head,intro,groups in [
            ('#ИЯЗ_251','',['ИЯЗ-251']),
            ('#ИОЗ_251, #ИОЗ_252','уточнены занятия по средам и ',['ИОЗ-251','ИОЗ-252'])]:
            with self.subTest(head=head):
                parsed=parse_post(self.item(head,intro))
                notice,a,b=parsed['operations']
                self.assertEqual(notice['intent'],'undated_extension')
                self.assertEqual(notice['destination_dates'],[])
                self.assertEqual(notice['destination_pairs'],[])
                for op,who in [(a,'Шаповала'),(b,'Башиловой')]:
                    self.assertEqual((op['type'],op['groups'],op['teachers'],op['source_dates'],op['source_pairs']),
                                     ('cancel',groups,[who],['2026-09-28'],[]))
                base=self.base()
                amended,report=reconcile(base,self.item(head,intro))
                self.assertEqual(amended,base)
                self.assertEqual(report['status'],'irrelevant')

    def matched_item(self, **kwargs):
        item=self.item(**kwargs)
        item['text']=item['text'].replace('Шаповала','Челнокова')
        return item

    def test_only_the_two_verified_rows_change_in_full_production_adapter(self):
        item=self.matched_item()
        base=self.base()
        journal=[]
        amended,notices,applied=apply_verified_changes(base,[item],journal=journal)
        self.assertEqual([e['id'] for e in amended if e.get('cancelled')],['0','1'])
        self.assertEqual(len(applied),1)
        self.assertFalse(notices)
        self.assertEqual(len(journal),2)
        self.assertEqual({e['id']:e for e in amended}['3'],base[3])

    def test_requires_exactly_one_valid_excel_match_per_teacher(self):
        base=self.base()
        for rows in (base[1:],
                     [*base,dict(base[0],id='extra',time='15:40')],
                     [dict(base[0],time='03:30'),*base[1:]],
                     [dict(base[0],parallel_id='split'),*base[1:]]):
            with self.subTest(rows=len(rows)):
                amended,report=reconcile(rows,self.matched_item())
                self.assertEqual(amended,rows)
                self.assertEqual(report['status'],'review')

    def test_subgroup_wrong_weekday_and_ambiguous_dates_require_review(self):
        base=self.base()
        for item in (self.matched_item(head='#ИОЗ_231, подгруппа 2'),
                     self.matched_item(when='в субботу 28.09'),
                     self.matched_item(when='28.09 и 05.10'),
                     self.matched_item(when='28.09, если не будет замены')):
            with self.subTest(item=item['text']):
                amended,report=reconcile(base,item)
                self.assertEqual(amended,base)
                self.assertEqual(report['status'],'review')

    def test_undated_extension_without_clear_cancellation_never_writes(self):
        base=self.base()
        for item in (post('#ИОЗ_231 — продлены даты занятий доц. Шаповала и доц. Башиловой по субботам.'),
                     self.item(ending='не будет в старой аудитории'),
                     self.item(ending='может не быть')):
            amended,report=reconcile(base,item)
            self.assertEqual(amended,base)
            self.assertEqual(report['status'],'review')
