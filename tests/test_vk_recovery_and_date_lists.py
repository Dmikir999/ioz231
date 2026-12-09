import unittest
from scripts.vk_language import parse_post

class RecoveryAndDateListTests(unittest.TestCase):
    def test_real_19617_recovery_keeps_original_day(self):
        item=dict(date=1765457232,text=('#ИОЗ_231 — сегодняшние семинары асс. Ерназарова '
            'будут восстановлены в пятницу 19.12, III-IV пары, ауд. 3305.'))
        op,=parse_post(item)['operations']
        self.assertEqual((op['type'],op['source_dates'],op['destination_dates'],op['destination_pairs']),
                         ('transfer',['2025-12-11'],['2025-12-19'],[3,4]))
        self.assertEqual(op['kind'],'practice')
        self.assertEqual(op['source_pairs'],[])

    def test_real_20193_appointment_dates_are_never_cancellation_dates(self):
        item=dict(date=1789808676,text=('#ИОЗ_231 — занятия доц. Гуськова уточнены в пятницы: '
            'пройдут 09.10, 16.10, 30.10. Не будет занятий в пятницы 25.09, субботу 26.09, понедельник 28.09.'))
        parsed=parse_post(item);self.assertFalse(parsed['unparsed'])
        self.assertEqual([o['destination_dates'] for o in parsed['operations'] if o['type']=='scheduled'],
                         [['2026-10-09'],['2026-10-16'],['2026-10-30']])
        cancel,=[o for o in parsed['operations'] if o['type']=='cancel']
        self.assertEqual(cancel['source_dates'],['2026-09-25','2026-09-26','2026-09-28'])
        self.assertEqual(cancel['teachers'],['Гуськова'])
        self.assertTrue(parsed['requires_review'])

    def test_recovery_without_explicit_original_day_does_not_invent_it(self):
        parsed=parse_post(dict(date=1765457232,text=('#ИОЗ_231 — семинары асс. Ерназарова '
            'будут восстановлены в пятницу 19.12, III-IV пары.')))
        self.assertTrue(all(not o['source_dates'] for o in parsed['operations']))

    def test_new_cancellation_teacher_does_not_inherit_first_teacher(self):
        parsed=parse_post(dict(date=1789808676,text=('#ИОЗ_231 — занятия доц. Гуськова '
            'пройдут 09.10. Не будет занятий доц. Ивановой 25.09.')))
        self.assertTrue(parsed['requires_review'])
        self.assertFalse(any(o['type']=='cancel' and o['teachers']==['Гуськова'] for o in parsed['operations']))
