"""Real archive clause regressions and counterfactual reconciliation tests."""
import json
from pathlib import Path
import unittest
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post

POSTS = {p['id']: p for p in json.loads((Path(__file__).parent/'fixtures'/'vk_archive_iteration_07.json').read_text())}

class ArchiveIteration07(unittest.TestCase):
    def test_group_date_and_kind_are_not_crossed(self):
        report = parse_post(POSTS[19983])
        self.assertFalse(report['unparsed'], report)
        self.assertEqual([(o['groups'],o['source_date'],o['destination_date'],o['destination_pairs'],o['kind']) for o in report['operations']], [
            (['ИОЗ-221'],'2026-05-08','2026-05-15',[5,6],None),
            (['ИОЗ-222'],'2026-05-08','2026-06-05',[5,6],'practice')])
        self.assertTrue(all(not o['rooms'] and any('3207' in f for f in o['flags']) for o in report['operations']))

    def test_group_slot_contrast(self):
        report = parse_post(POSTS[19999])
        self.assertFalse(report['unparsed'], report)
        self.assertEqual([(o['groups'],o['destination_date'],o['destination_pairs']) for o in report['operations']], [
            (['ПОБИ-252'],'2026-06-11',[1,2]),(['ПОБИ-251'],'2026-06-11',[3,4])])
        self.assertTrue(report['requires_review'])

    def test_explicit_common_room_only_applies_named_group(self):
        notice = post('#ИОЗ_232, #ИОЗ_231 — в пятницу 27.11 на V-VI парах пройдут занятия доц. Нидерман для группы ИОЗ-232, а на VII-VIII парах пройдут занятия доц. Нидерман для группы ИОЗ-231. Для обеих групп ауд. 3205.')
        rows = [lesson('2026-11-27',t) for t in ('15:40','17:10','18:40','20:10')]
        updated, report = reconcile(rows,notice)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual([r['room'] for r in updated],['3406','3406','3205','3205'])
        for original,replacement in [('Для обеих групп ауд.','Ауд.'),('для группы ИОЗ-231.','для группы ИОЗ-232.'),('в пятницу 27.11','в субботу 27.11'),('в пятницу 27.11','в пятницу 31.11'),('пройдут занятия доц. Нидерман для группы ИОЗ-231','пройдут занятия доц. Нидерман')]:
            with self.subTest(replacement=replacement):
                updated, report = reconcile(rows,dict(notice,text=notice['text'].replace(original,replacement)))
                self.assertEqual(report['status'],'review',report)
                self.assertEqual(updated,rows)

    def test_explicit_different_dates_do_not_transfer_neighbor(self):
        notice=post('#ИОЗ_232, #ИОЗ_231 — занятия доц. Нидерман перенесены с пятницы 11.12 на пятницу 27.11 на V-VI парах для группы ИОЗ-232, а семинары для группы ИОЗ-231 на пятницу 04.12 на VII-VIII парах.')
        rows=[dict(lesson('2026-12-11',t),kind='Практика') for t in ('18:40','20:10')]
        updated,report=reconcile(rows,notice)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual([(r['date'],r['time']) for r in updated],[('2026-12-04','18:40'),('2026-12-04','20:10')])
        wrong=[dict(r,kind='Лекция') for r in rows]
        updated,report=reconcile(wrong,notice)
        self.assertEqual(report['status'],'review',report)
        self.assertEqual(updated,wrong)

    def test_empty_table_is_not_silently_discarded(self):
        for tail in ('', '\n#ИОЗ_232 — 27.11 занятия доц. Нидерман пройдут в ауд. 3205.', '\nЗанятия на 04.12:\nVII пара - доц. Нидерман'):
            bulletin = post('#ИОЗ_231 — 27.11 занятия доц. Нидерман пройдут в ауд. 3205.\nЗанятия на 27.11:'+tail)
            rows=[lesson('2026-11-27','18:40')]
            parsed=parse_post(bulletin)
            self.assertTrue(any('Заголовок таблицы' in x['reason'] for x in parsed['unparsed']),parsed)
            updated,report=reconcile(rows,bulletin)
            self.assertEqual(report['status'],'review',report)
            self.assertEqual(updated,rows)

    def test_real_table_still_works(self):
        report=parse_post(POSTS[20487])
        self.assertFalse(report['unparsed'],report)
        self.assertEqual([o['destination_pairs'] for o in report['operations']],[[1],[2],[3,4]])
