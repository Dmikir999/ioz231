"""Field-by-field checks on real VK publications, not merely parser success."""
import json
import unittest
from pathlib import Path
from scripts.vk_language import parse_post, pair_numbers

FIXTURE=json.loads((Path(__file__).parent/'vk_real_bulletins.json').read_text(encoding='utf-8'))
# type, exact original groups, teachers, source date/pairs, destination date/pairs, rooms
# Missing information is None / []; never invent an original slot.
EXPECTED={
20471:[('transfer',['ИСТОБЩ-262'],['Жукоцкой'],'12-17',[3],'12-17',[5],['3504'])],
20470:[('transfer',['УЧИСТ-261'],['Жукоцкой'],'12-03',[2],'12-17',[3],['3504'])],
20469:[('transfer',['РУЛ-251'],['Сидоровой'],'12-09',[],'12-04',[2],[]),
       ('transfer',['РУЛ-251.3'],['Пучковой'],'12-09',[],'12-16',[2],[]),
       ('scheduled',['РЛ-221'],['Сидоровой'],None,[],'12-10',[8],[])],
20468:[('scheduled',['ИОЗ-242'],['Пучковой'],None,[],'12-16',[3,4],['3503'])],
20467:[('room',['УЧФИЛ-261.1'],['Пыхтиной'],'11-26',[],None,[],['3403'])],
20466:[('transfer',['ИЯЗ-251'],['Васильева'],'11-27',[3],'12-11',[3],['3207'])],
20465:[('transfer',['ИОЗ-231'],['Нидерман'],'12-11',[8],'11-27',[8],[]),
       ('transfer',['ИОЗ-232'],['Водолазова'],'12-11',[8],'11-27',[8],[])],
20464:[('transfer',['УЧФИЛ-261'],['Полтавец'],'12-02',[],'12-04',[4],[]),
       ('transfer',['УЧФИЛ-261'],['Райковой'],'12-02',[],'12-22',[3],[]),
       ('transfer',['УЧФИЛ-261'],['Кудекиной'],'12-02',[],'12-22',[4],[]),
       ('transfer',['УЧФИЛ-262.5'],['Щербаковой'],'12-02',[],'12-16',[1,2],[])],
20463:[('scheduled',['ИОЗ-241'],['Масловой'],None,[],'12-16',[3,4],['3509'])],
20462:[('transfer',['ИОЗ-242'],['Масловой'],'12-29',[],'12-25',[3,4],['3509'])],
20461:[('scheduled',['ИСТОБЩ-263'],['Масловой'],None,[],'12-04',[2],['3509'])],
20460:[('transfer',['ИСТ-241'],['Яковлевой'],'12-11',[4],'12-01',[4],['2310'])],
20458:[('scheduled',['ИЯЗ-221'],['Носова'],None,[],'12-09',[5,6],['3308'])],
20457:[('room',['УЧИСТ-261'],['Щербаковой'],'11-25',[],None,[],['3306']),
       ('room',['ФМК-25'],['Лапутиной'],'11-25',[],None,[],['3405']),
       ('room',['ИОЗ-242.4'],['Пучковой'],'11-25',[],None,[],['3406']),
       ('room',['ИОЗ-22'],['Нидерман'],'11-25',[],None,[],['3409'])],
20455:[('transfer',['УЧИСТ-261'],['Закирова'],'12-04',[],'12-14',[4],['3607'])],
20454:[('room',['ЗФАН-241.1','ЗФАН-242.2'],['Захаровой'],'11-24',[],None,[],['2204']),
       ('room',['ИСТ-241','ИЯЗ-221'],['Щулепниковой'],'11-24',[],None,[],['3604']),
       ('room',['ИСТ-231'],['Ерназарова'],'11-24',[],None,[],['3607'])],
20453:[('restriction',['ИСТ-251'],['Кувшиновой'],None,[],'12-17',[3],[])],
20452:[('transfer',['ИЯЗ-221'],['Носова','Пучковой'],'12-29',[],'12-08',[5,6],['3308','3304'])],
20451:[('transfer',['УЧИСТ-261'],['Челноковой'],'12-04',[],'11-30',[3],['3607'])],
20448:[('room',['ИСТОБЩ-2'],['Закирова'],'11-23',[],None,[],['3305']),
       ('room',['ИСТ-231'],['Смирновой'],'11-23',[],None,[],['3506']),
       ('room',['РУЛ-26'],['Романовой'],'11-23',[],None,[],['3607'])],
20445:[('transfer',['ИОЗ-221','ИОЗ-222'],['Набокиной'],'12-29',[],'12-21',[7,8],['3603'])],
20444:[('room',['ИСТОБЩ-263'],['Шаповаленко'],'11-21',[],None,[],['3307']),
       ('room',['ОИ-251М'],['Королева'],'11-21',[],None,[],['3306'])],
}
def snapshot(op):
    return (op['type'],op['groups'],op['teachers'],
            op['source_date'][5:] if op['source_date'] else None,op['source_pairs'],
            op['destination_date'][5:] if op['destination_date'] else None,op['destination_pairs'],op['rooms'])

class RealBulletinTests(unittest.TestCase):
    def test_respective_rooms_are_attributed_without_applying_unknown_slots(self):
        post = dict(id=19856, date=1774000000, owner_id=-70091881,
                    text='#ИОЗ_231, #ИОЗ_242 — занятия ст.пр. Водолазова и проф. Вяземского '
                         'перенесены с субботы 04.04 на субботу 11.04, ауд. 2310 и 3509 соответственно.')
        result = parse_post(post)
        self.assertEqual([(o['teachers'], o['rooms'], o['destination_dates']) for o in result['operations']],
                         [(['Водолазова'], ['2310'], ['2026-04-11']), (['Вяземского'], ['3509'], ['2026-04-11'])])
        self.assertTrue(result['requires_review'])
        self.assertEqual(pair_numbers('на IV-е пары'), [4])

    def test_destination_matrix_separates_common_and_group_lessons(self):
        post = dict(id=20006, date=1779000000, owner_id=-70091881,
                    text='#ИОЗ_231, #ИОЗ_222 — перенесены занятия с понедельника 01.06 на четверг 21.05: '
                         'V пара — семинар с ИОЗ-222 доц. Калабуховой, ауд. 3207; '
                         'VI пара — лекция доц. Калабуховой для всех групп, ауд. 3207; '
                         'VII пара — семинар с ИОЗ-231 доц. Закирова, ауд. 3215.')
        result = parse_post(post)
        self.assertFalse(result['unparsed'])
        self.assertEqual([(o['groups'], o['destination_pairs'], o['rooms']) for o in result['operations']],
                         [(['ИОЗ-222'], [5], ['3207']), (['ИОЗ-231', 'ИОЗ-222'], [6], ['3207']),
                          (['ИОЗ-231'], [7], ['3215'])])
        self.assertTrue(result['requires_review'])
        self.assertTrue(all('Требуется сверить исходные пары составного переноса' in o['flags']
                            for o in result['operations']))
        unknown = dict(post, text=post['text'].replace('семинар с ИОЗ-222', 'семинар с ИОЗ-241'))
        self.assertTrue(parse_post(unknown)['unparsed'])

    def test_dates_and_times_clarified_without_list_are_notice(self):
        post = dict(id=19748, date=1771494000, owner_id=-70091881,
                    text='#ИОЗ_231, #ИОЗ_232 — во вторник и субботы уточнены даты и время '
                         'проведения обязательных лекций по "Летней педагогической практики".')
        result = parse_post(post)
        op, = result['operations']
        self.assertEqual((op['type'], op['groups'], op['subject_evidence']),
                         ('notice', ['ИОЗ-231', 'ИОЗ-232'], ['Летней педагогической практики']))
        self.assertEqual(op['source_dates'], [])
        self.assertEqual(op['destination_dates'], [])
        self.assertTrue(result['requires_review'])

    def test_dotted_start_time_after_room_is_not_a_date(self):
        post = dict(id=19674, date=1768216856, owner_id=-70091881,
                    text='#ИОЗ_231 — завтра состоится консультация доц. Ткаченко в ауд. 3210 с 13.00.')
        op, = parse_post(post)['operations']
        self.assertEqual((op['destination_dates'], op['destination_times'], op['rooms']),
                         (['2026-01-13'], ['13:00'], ['3210']))
        post['text'] = '#ИОЗ_231 — занятие доц. Ткаченко перенесено с 13.01 на 14.01, VII пара.'
        op, = parse_post(post)['operations']
        self.assertEqual((op['source_dates'], op['destination_dates']), (['2026-01-13'], ['2026-01-14']))

    def test_new_sentence_with_its_own_date_and_slot(self):
        post = dict(id=20295, date=1791300000, owner_id=-70091881,
                    text='#ИОЗ_231, подгруппа 4 — в среду 14.10 пройдёт одно занятие доц. Пучковой '
                         'на III паре, ауд. 3406. В среду 23.12 пройдут занятия доц. Пучковой на III-IV парах.')
        result = parse_post(post)
        self.assertEqual([(o['destination_dates'], o['destination_pairs'], o['rooms'], o['subgroup'])
                          for o in result['operations']],
                         [(['2026-10-14'], [3], ['3406'], 'подгруппа 4'),
                          (['2026-12-23'], [3, 4], [], 'подгруппа 4')])

    def test_exam_does_not_supply_transfer_date_and_relative_weekday_is_local(self):
        from datetime import datetime
        from scripts.domain import TZ
        post = dict(id=19660, date=int(datetime(2025, 12, 22, 16, tzinfo=TZ).timestamp()),
                    owner_id=-70091881,
                    text='#ИОЗ_231 — занятия доц. Королева перенесены с субботы 27.12.2025 '
                         'на четверг 25.12, I-II пары, ауд. 3205. Зачётные занятия вернулись '
                         'на пятницу 26.12.\nВ связи с этим занятие доц. Челноковой в этот '
                         'четверг пройдёт на IV паре в ауд. 3607.')
        result = parse_post(post)
        first, second = result['operations']
        self.assertEqual(first['destination_dates'], ['2025-12-25'])
        self.assertEqual((second['destination_dates'], second['destination_pairs']), (['2025-12-25'], [4]))
        self.assertTrue(result['requires_review'])
        self.assertTrue(result['unparsed'][0]['text'].startswith('Зачётные занятия'))
        post['date'] = int(datetime(2025, 12, 26, 11, tzinfo=TZ).timestamp())
        late = parse_post(post)
        self.assertTrue(any('Относительный день недели уже прошёл' in x['reason'] for x in late['unparsed']))

    def test_exam_sentence_does_not_change_source_date(self):
        post = dict(id=20018, date=1779000000, owner_id=-70091881,
                    text='#ИОЗ_231 — 02.06 (вторник) назначены занятия доц. Шевченко '
                         '(вместо 09.06). Зачет у группы 11.06!')
        result = parse_post(post)
        op, = result['operations']
        self.assertEqual(op['source_dates'], ['2026-06-09'])
        self.assertEqual(op['destination_dates'], ['2026-06-02'])
        self.assertTrue(result['requires_review'])

    def test_two_named_appointments_preserve_slot_and_room_per_teacher(self):
        post = dict(id=19803, date=1774000000, owner_id=-70091881,
                    text='#ИОЗ_231 — в среду 25.03 занятия доц. Рагимовой пройдут на IV-V парах '
                         'в ауд. 3403, а занятия ст.пр. Пыхтиной на VI-VII парах в ауд. 3604.')
        result = parse_post(post)
        self.assertFalse(result['unparsed'])
        self.assertEqual([(o['teachers'], o['destination_dates'], o['destination_pairs'], o['rooms'])
                          for o in result['operations']],
                         [(['Рагимовой'], ['2026-03-25'], [4, 5], ['3403']),
                          (['Пыхтиной'], ['2026-03-25'], [6, 7], ['3604'])])

    def test_two_transfers_inherit_only_the_predicate(self):
        post = dict(id=19951, date=1777000000, owner_id=-70091881,
                    text='#ИОЗ_231 — занятие проф. Жукоцкой перенесено с четверга 07.05 на четверг '
                         '21.05, IV пара, а занятие доц. Сахаровой с четверга 07.05 на четверг '
                         '28.05, I пара.')
        result = parse_post(post)
        self.assertFalse(result['unparsed'])
        self.assertEqual([(o['teachers'], o['source_dates'], o['destination_dates'], o['destination_pairs'])
                          for o in result['operations']],
                         [(['Жукоцкой'], ['2026-05-07'], ['2026-05-21'], [4]),
                          (['Сахаровой'], ['2026-05-07'], ['2026-05-28'], [1])])

    def test_cancellation_mentions_illness_without_second_teacher(self):
        post = dict(id=19757, date=1771876800, owner_id=-70091881,
                    text='#ИОЗ_231 — 24.02 занятий доц. Баженовой в связи с болезнью преподавателя не будет.')
        op, = parse_post(post)['operations']
        self.assertEqual(op['teachers'], ['Баженовой'])
        self.assertEqual(op['type'], 'cancel')

    def test_quoted_course_after_preposition(self):
        post = dict(id=19865, date=1777000000, owner_id=-70091881,
                    text='❗ #ИОЗ_231 — во вторник 28.04 занятия по "Практическому курсу..." пройдут только на II паре.')
        op, = parse_post(post)['operations']
        self.assertEqual(op['teachers'], [])
        self.assertEqual(op['subject_evidence'], ['Практическому курсу...'])
        self.assertEqual((op['type'], op['destination_pairs']), ('restriction', [2]))

    def test_all_real_fields(self):
        self.assertEqual(set(EXPECTED),{x['id'] for x in FIXTURE['posts']})
        for p in FIXTURE['posts']:
            with self.subTest(post=p['id']):
                report=parse_post(p)
                self.assertEqual(report['status'],'recognized',report)
                self.assertEqual([snapshot(op) for op in report['operations']],EXPECTED[p['id']])
    def test_review_flags(self):
        by_id={p['id']:parse_post(p) for p in FIXTURE['posts']}
        for id in (20469,20464,20452,20453,20451):
            self.assertTrue(by_id[id]['requires_review'],id)
        self.assertEqual(by_id[20468]['operations'][0]['subgroup'],'подгруппа 3')
        self.assertEqual(by_id[20460]['operations'][0]['subgroup'],'подгруппа 2')
        self.assertEqual(by_id[20457]['operations'][-1]['subgroup'],'КВ')
        self.assertTrue(any('противоречит' in f for o in by_id[20469]['operations'] for f in o['flags']))
        self.assertTrue(any('противоречит' in f for o in by_id[20464]['operations'] for f in o['flags']))
        self.assertEqual(by_id[20471]['operations'][0]['same_day_inferred'],True)
    def test_pair_range(self):
        self.assertEqual(pair_numbers('I–VIII пары'),list(range(1,9)))
        self.assertEqual(pair_numbers('1–4 пары'),[1,2,3,4])
        self.assertEqual(pair_numbers('8-й паре'),[8])
if __name__=='__main__':unittest.main()
