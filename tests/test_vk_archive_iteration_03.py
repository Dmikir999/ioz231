"""Original VK examples and safety controls for the room-bulletin grammar."""
import json
import unittest
from pathlib import Path
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post

POSTS = {p['id']: p for p in json.loads(
    (Path(__file__).parent/'fixtures'/'vk_archive_iteration_03.json').read_text(encoding='utf-8'))}

class ArchiveIteration03Tests(unittest.TestCase):
    def test_adjacent_explicit_tags_from_archive(self):
        expected = {
            19187: [(['ЗФАН-232','РЛ-22'], ['Баликовой'], ['3403'])],
            19208: [(['СОЦ-25','ИОЗ-24'], ['Андреева'], ['3606'])],
            19214: [(['ЗФАН-24','РЛ-24'], ['Тарапата'], ['3407'])],
            19309: [(['РЛ-242','РЛ-252'], ['Калашникова'], ['3605']),
                    (['ИОЗ-21','ИЯЗ-21'], ['Козловой'], ['2207'])]}
        for pid, wanted in expected.items():
            with self.subTest(pid=pid):
                result = parse_post(POSTS[pid])
                self.assertFalse(result['unparsed'], result)
                actual = [(o['groups'],o['teachers'],o['rooms']) for o in result['operations']]
                for item in wanted:
                    self.assertIn(item, actual)
                self.assertTrue(all(o['type']=='room' for o in result['operations']))

    def test_adjacent_tags_do_not_leak_previous_group(self):
        message=post('Изменение аудиторий на пятницу, 27 ноября:\n'
                     '#ИОЗ_231 — занятие доц. Нидерман в ауд. 3205.\n'
                     '#ИОЗ_232 #ИЯЗ_231 — занятие доц. Нидерман в ауд. 3607.')
        result=parse_post(message)
        self.assertFalse(result['unparsed'])
        self.assertEqual([o['groups'] for o in result['operations']],
                         [['ИОЗ-231'],['ИОЗ-232','ИЯЗ-231']])
        base=[lesson('2026-11-27','18:40')]
        updated,report=reconcile(base,message)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(updated[0]['room'],'3205')

    def test_adjacent_tags_are_not_bare_prose_or_exceptions(self):
        base=[lesson('2026-11-27','18:40')]
        for text in ('#ИОЗ_232 ИОЗ-231 — занятие доц. Нидерман 27.11 в ауд. 3205.',
                     '#ИОЗ_232 — занятие доц. Нидерман 27.11 в ауд. 3205, кроме #ИОЗ_231.',
                     '#ИОЗ_231 #ИОЗ_232 — возможно занятие доц. Нидерман 27.11 в ауд. 3205.'):
            with self.subTest(text=text):
                updated,report=reconcile(base,post(text))
                self.assertEqual(updated,base)
                self.assertEqual(report['status'],'review')

    def test_original_parenthesized_ranges(self):
        result=parse_post(POSTS[19223])
        self.assertFalse(result['unparsed'])
        self.assertEqual([(o['teachers'],o['source_pairs'],o['rooms']) for o in result['operations'][2:]],
                         [(['Яковлевой'],[4,5,6,7],['3306']),
                          (['Носова'],[6,7],['3305']),
                          (['Ковальчук'],[6,7],['3504'])])

    def test_parenthesized_range_restricts_mutation(self):
        message=post('Изменение аудиторий на пятницу, 27 ноября:\n'
                     '#ИОЗ_231 — пары (6-7) доц. Нидерман пройдут в ауд. 3205.')
        base=[lesson('2026-11-27',t) for t in ('15:40','17:10','18:40','20:10')]
        updated,report=reconcile(base,message)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual([r['room'] for r in updated],['3406','3205','3205','3406'])
        for invalid in ('(7-6)','(6-9)','(0-7)'):
            modified=dict(message,text=message['text'].replace('(6-7)',invalid))
            updated,report=reconcile(base,modified)
            self.assertEqual(updated,base)
            self.assertEqual(report['status'],'review')

    def test_original_contrast_preserves_teacher_room_binding(self):
        result=parse_post(POSTS[20201])
        self.assertFalse(result['unparsed'])
        self.assertEqual([(o['teachers'],o['rooms'],o['source_date']) for o in result['operations']],
                         [(['Сахаровой'],['3207'],'2026-09-22'),(['Жукоцкой'],['3215'],'2026-09-22')])

    def test_contrast_applies_atomically_and_not_to_other_lessons(self):
        message=post('Изменение аудиторий на пятницу, 27 ноября:\n'
                     '#ИОЗ_231 — занятия доц. Нидерман в ауд. 3205, а занятия доц. Козловой в ауд. 3307.')
        base=[lesson('2026-11-27','17:10'),lesson('2026-11-27','18:40','Доц. А.А. Козлова'),
              lesson('2026-11-27','20:10','Проф. Иванов')]
        updated,report=reconcile(base,message)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual([r['room'] for r in updated],['3205','3307','3406'])
        missing=base[:1]+base[2:]
        updated,report=reconcile(missing,message)
        self.assertEqual(updated,missing)
        self.assertEqual(report['status'],'review')

    def test_explicit_relative_origin_from_archive(self):
        op,=parse_post(POSTS[18777])['operations']
        self.assertEqual((op['source_date'],op['destination_date'],op['destination_pairs'],op['rooms']),
                         ('2025-04-24','2025-05-28',[1],['3305']))
        message=post('#ИОЗ_231 — занятие доц. Нидерман перенесено с сегодняшнего дня на V пару в пятницу 27.11, ауд. 3205.')
        base=[lesson('2026-11-26','18:40')]
        updated,report=reconcile(base,message)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual((updated[0]['date'],updated[0]['time'],updated[0]['room']),('2026-11-27','15:40','3205'))
        changed,report=reconcile(base,dict(message,edited=message['date']+86400))
        self.assertEqual(changed,base)
        self.assertEqual(report['status'],'review')

    def test_original_two_date_contrasts(self):
        result=parse_post(POSTS[19268])
        self.assertFalse(result['unparsed'])
        self.assertEqual([(o['teachers'],o['source_date'],o['destination_date'],o['destination_pairs']) for o in result['operations']],
                         [(['Титовой'],'2025-10-09','2025-11-20',[3]),
                          (['Титовой'],'2025-10-10','2025-11-12',[1,2])])

    def test_two_date_contrasts_atomic_and_no_partial_fallback(self):
        message=post('#ИОЗ_231 — занятия доц. Нидерман переносятся вместо четверга 26.11 на пятницу 27.11, V пара, а с пятницы 04.12 на пятницу 11.12, VI пара.')
        base=[lesson('2026-11-26','18:40'),lesson('2026-12-04','20:10')]
        updated,report=reconcile(base,message)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual([(r['date'],r['time']) for r in updated],[('2026-11-27','15:40'),('2026-12-11','17:10')])
        for modified in (message['text'].replace('V пара','неизвестное время'),
                         message['text'].replace('четверга 26.11','пятницы 26.11'),
                         message['text'].replace('пятницу 11.12','пятницу 27.11')):
            updated,report=reconcile(base,dict(message,text=modified))
            self.assertEqual(updated,base)
            self.assertEqual(report['status'],'review')
        updated,report=reconcile(base[:1],message)
        self.assertEqual(updated,base[:1])
        self.assertEqual(report['status'],'review')

    def test_cohort_only_real_bulletin_retained_for_review(self):
        from datetime import date
        from scripts.vk_source import sync_history, active_posts
        from scripts.vk_registry import build_registry
        periods=[(date(2026,5,1),date(2026,5,31))]
        message=POSTS[20003]
        other=dict(message,id=20004,text=message['text'].replace('#ИОЗ_23','#ИОЗ_24'))
        notice=dict(message,id=20005,text='#ИОЗ_23 — списки подгрупп для сессии.')
        history,warnings=sync_history([], [message,other,notice], lambda ids: [], periods)
        self.assertEqual([(p['id'],p['state']) for p in history],[(20003,'scope_review')])
        self.assertFalse(active_posts(history,periods))
        self.assertEqual(len(warnings),1)
        self.assertEqual(build_registry(history,periods,[],[],[],{})[0]['status'],'review')
        base=[lesson('2026-05-19','18:40','Доц. Звонарева')]
        updated,report=reconcile(base,message,periods)
        self.assertEqual(updated,base)
        self.assertNotEqual(report['status'],'applicable')
        self.assertFalse(sync_history([], [message], lambda ids: [], [(date(2026,11,1),date(2026,12,30))])[0])

    def test_missing_rank_dot_and_second_dated_transfer(self):
        report=parse_post(POSTS[19497])
        self.assertFalse(report['unparsed'],report)
        self.assertEqual([(o['teachers'],o['source_date'],o['destination_date'],o['destination_pairs'],o['rooms']) for o in report['operations']],
                         [(['Полежаевой'],'2025-12-03','2025-12-16',[3],['2204']),
                          (['Чуриловой'],'2025-12-11','2025-12-03',[3,4],['3210'])])
        message=post('#ИОЗ_231 — занятие доц Нидерман перенесено с четверга 26.11 на пятницу 27.11, V пара, ауд. 3205. В пятницу 11.12 на VI паре в ауд. 3307 пройдёт занятие доц. Козловой вместо пятницы 04.12.')
        base=[lesson('2026-11-26','18:40'),lesson('2026-12-04','20:10','Доц. А.А. Козлова')]
        updated,report=reconcile(base,message)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual([(r['date'],r['time'],r['room']) for r in updated],[('2026-11-27','15:40','3205'),('2026-12-11','17:10','3307')])
        updated,report=reconcile(base[:1],message)
        self.assertEqual(updated,base[:1])
        self.assertEqual(report['status'],'review')
