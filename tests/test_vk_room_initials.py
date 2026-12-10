"""A room-only notice can identify a teacher by initials without a rank."""
import json
from pathlib import Path
import unittest

from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson, post


class RoomInitialsTests(unittest.TestCase):
    def test_archive_has_initials_and_keeps_parallel_groups(self):
        data = json.loads((Path(__file__).parent / 'fixtures/vk_room_initials.json').read_text())
        parsed = parse_post(data['post'])
        self.assertFalse(parsed['unparsed'])
        for groups, teacher, room, pairs in data['labels']:
            with self.subTest(groups=groups):
                op, = (op for op in parsed['operations'] if op['groups'] == groups)
                self.assertEqual((op['type'], op['teachers'], op['rooms'], op['source_pairs']),
                                 ('room', [teacher], [room], pairs))
                self.assertEqual(op['source_date'], '2026-09-18')

    def test_one_initial_is_not_equivalent_to_another_or_an_ambiguous_match(self):
        message = post('Изменение аудиторий на пятницу, 11 декабря:\n'
                       '#ИОЗ_231 — занятие Г.А. Нидерман пройдёт на VII паре в ауд. 3507.')
        winner = lesson('2026-12-11', '18:40', 'Доц. Г. А. Нидерман')
        other = lesson('2026-12-11', '20:10', 'Доц. И.А. Нидерман')
        rows, result = reconcile([winner, other], message)
        self.assertEqual(result['status'], 'applicable', result)
        self.assertEqual(rows[0]['room'], '3507')
        self.assertEqual(rows[1], other)
        for txt,base in ((message['text'], [dict(other, time='18:40')]),
                         (message['text'].replace('Г.А.', 'Г.'), [winner, dict(other, teacher='Проф. Г.Н. Нидерман')])):
            rows, result = reconcile(base, dict(message, text=txt))
            self.assertEqual(result['status'], 'review', result)
            self.assertEqual(rows, base)

    def test_inflected_surname_matches_only_with_the_written_initials(self):
        message = post('Изменение аудиторий на пятницу, 11 декабря:\n'
                       '#ИОЗ_231 — занятия Г.А. Сидоровой пройдут в ауд. 3507.')
        a = lesson('2026-12-11', '18:40', 'Ст. преп. Г.А. Сидорова')
        b = lesson('2026-12-11', '20:10', 'Ст. преп. Г.Н. Сидорова')
        rows, result = reconcile([a,b],message)
        self.assertEqual(result['status'],'applicable',result)
        self.assertEqual([r['room'] for r in rows],['3507','3406'])

    def test_no_inference_from_subject_or_a_transfer(self):
        for statement in ('занятие по «Книга Г.А. Сидоровой» пройдёт в ауд. 3507',
                          'занятие Г.А. Сидоровой перенесено с 11.12 на 18.12 на VII пару'):
            message = post('Изменение аудиторий на пятницу, 11 декабря:\n#ИОЗ_231 — '+statement)
            op, = parse_post(message)['operations']
            self.assertEqual(op['teachers'], [])
