import unittest
from scripts.vk_language import parse_post

class DatedTableTests(unittest.TestCase):
    def test_real_20487_rows_keep_teacher_pair_and_date(self):
        item=dict(date=1796135236,text=('#ИСТОБЩ_261 — занятия на 02.12:\n'
             'I пара - доц. Казенина\nII пара - доц. Набокина\nIII-IV пары - доц. Закиров'))
        parsed=parse_post(item)
        self.assertFalse(parsed['unparsed'])
        self.assertEqual([(o['teachers'],o['destination_pairs'],o['destination_dates']) for o in parsed['operations']],
                         [(['Казенина'],[1],['2026-12-02']),(['Набокина'],[2],['2026-12-02']),
                          (['Закиров'],[3,4],['2026-12-02'])])
        self.assertEqual(parsed['operations'][0]['evidence']['statement'],'I пара - доц. Казенина')
        self.assertEqual(parsed['operations'][0]['evidence']['table_date'],'02.12')

    def test_date_does_not_cross_blank_or_section_boundary(self):
        for boundary in ['\n','Группа ИСТОБЩ-262\n','Группа ИСТОБЩ-261\n','Уточнение будет позже.\n']:
            item=dict(date=1796135236,text=('#ИСТОБЩ_261 — занятия на 02.12:\n'
                'I пара - доц. Казенина\n'+boundary+'II пара - доц. Набокина'))
            with self.subTest(boundary=boundary):
                parsed=parse_post(item)
                self.assertEqual(len(parsed['operations']),1)
                self.assertTrue(parsed['unparsed'])
