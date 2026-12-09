import unittest
from scripts.vk_language import parse_post

class RemovedLessonsTests(unittest.TestCase):
    def test_real_19609_does_not_cancel_date_from_following_notice(self):
        item=dict(date=1765204140,text=(
            '#СОЦ_251 — убраны занятия ст.пр. Лакаева во вторник 09.12 и среду 17.12. '
            'Уточнены расписания в следующие пятницы и субботу 27.12.'))
        parsed=parse_post(item)
        cancel,notice=parsed['operations']
        self.assertEqual(cancel['type'],'cancel')
        self.assertEqual(cancel['source_dates'],['2025-12-09','2025-12-17'])
        self.assertEqual(cancel['teachers'],['Лакаева'])
        self.assertEqual(notice['type'],'notice')
        self.assertTrue(parsed['requires_review'])
        self.assertNotIn('2025-12-27',cancel['source_dates'])

    def test_other_removed_objects_and_negation_are_not_cancellations(self):
        for text in ['убраны аудитории занятий доц. Ивановой на 09.12',
                     'не убраны занятия доц. Ивановой на 09.12',
                     'обсуждается, будут ли убраны занятия доц. Ивановой на 09.12']:
            with self.subTest(text=text):
                parsed=parse_post(dict(date=1765204140,text='#ИОЗ_231 — '+text))
                self.assertFalse(any(o['type']=='cancel' for o in parsed['operations']))
