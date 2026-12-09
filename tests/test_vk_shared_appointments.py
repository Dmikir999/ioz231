import unittest
from scripts.vk_language import parse_post

class SharedAppointmentsTests(unittest.TestCase):
    def test_real_20138_tomorrow_is_shared_but_pairs_and_rooms_are_not(self):
        item=dict(date=1788865396,text=('#ИОЗ_231 — завтра на I паре состоится занятие '
            'доц. Казениной в ауд. 3605, на II-III парах пройдут занятия доц. Кокаревой в ауд. 3213.'))
        ops=parse_post(item)['operations']
        self.assertEqual([(o['teachers'],o['destination_pairs'],o['rooms'],o['destination_dates']) for o in ops],
                         [(['Казениной'],[1],['3605'],['2026-09-09']),(['Кокаревой'],[2,3],['3213'],['2026-09-09'])])

    def test_real_19819_second_predicate_can_be_omitted(self):
        item=dict(date=1773911026,text=('#ИОЗ_231 — во вторник 24.03 на II-й паре пройдёт '
            'занятие доц. Ртищевой в ауд. 3607, а на III-IV парах занятия доц. Челноковой в ауд. 3213.'))
        ops=parse_post(item)['operations']
        self.assertEqual([(o['teachers'],o['destination_pairs'],o['rooms'],o['destination_dates']) for o in ops],
                         [(['Ртищевой'],[2],['3607'],['2026-03-24']),(['Челноковой'],[3,4],['3213'],['2026-03-24'])])

    def test_conditional_prefix_cannot_be_lost_by_splitting(self):
        item=dict(date=1788865396,text=('#ИОЗ_231 — возможно завтра на I паре состоится занятие '
            'доц. Казениной в ауд. 3605, на II-III парах пройдут занятия доц. Кокаревой в ауд. 3213.'))
        result=parse_post(item)
        self.assertTrue(result['requires_review'])
        self.assertTrue(all(o['text_issues'] for o in result['operations']))
