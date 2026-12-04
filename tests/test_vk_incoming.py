"""First refresh after a new bulletin, with a frozen semester schedule."""
import copy
import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from scripts import engine
from scripts.vk_production import apply_verified_changes
from scripts.vk_registry import build_registry
from scripts.vk_source import OWNER, active_posts, post_url, sync_history

BASE = json.loads((Path(__file__).parent/'autumn_2026.json').read_text())['entries']
PERIODS = [(date(2026,9,1), date(2026,10,5)), (date(2026,11,3), date(2026,12,30))]
STAMP = int(datetime(2026,11,30,12,tzinfo=engine.TZ).timestamp())
GROUP = '#ИОЗ_231 — '
TUE, WED, THU = '2026-12-01', '2026-12-02', '2026-12-03'
LECTURE, PRACTICE, LOGIC = (TUE,'17:10'), (TUE,'18:40'), (TUE,'20:10')
TEACHER = dict(previous_teacher='Доц. А.Ю. Челнокова', teacher='Доц. И.А. Нидерман')
ROOM = dict(previous_room='3205', room='3304')
NEW_ROOM = 'завтра VI пара: смена аудитории с 3205 на 3304.'
NEW_TEACHER = '01.12 VII пара вместо доц. Челноковой занятие проведёт доц. Нидерман.'
CASES = [
    (GROUP+NEW_ROOM, {LECTURE: ROOM}),
    (GROUP+NEW_TEACHER, {PRACTICE: TEACHER}),
    (GROUP+'01.12 лекция доц. Челноковой перенесена с VI пары на V пару.',
     {LECTURE: dict(time='15:40', end='17:00', previous_time='17:10', previous_date=TUE)}),
    (GROUP+'02.12 лекции доц. Ткаченко на VI-VII парах отменены.',
     {(WED,'17:10'): dict(cancelled=True), (WED,'18:40'): dict(cancelled=True)}),
    (GROUP+'занятие проф. Черненькой перенесено с VIII пары 01.12 на V пару 03.12, ауд. 3412.',
     {LOGIC: dict(date=THU, weekday=3, time='15:40', end='17:00', previous_time='20:10',
                  previous_date=TUE, previous_room='3506', room='3412')}),
    ('Изменение аудиторий на вторник, 1 декабря:\n'+GROUP+'лекция доц. Челноковой в ауд. 3207.',
     {LECTURE: dict(previous_room='3205', room='3207')}),
    ('#ИОЗ_232, #ИОЗ_231 — лекция доц. Челноковой перенесена с VI пары 01.12 на 03.12 — '
     'VIII пара с группой ИОЗ-232, VII пара с группой ИОЗ-231.',
     {LECTURE: dict(date=THU, weekday=3, time='18:40', end='20:00', previous_time='17:10', previous_date=TUE)}),
    (GROUP+NEW_ROOM+'\n'+GROUP+NEW_TEACHER, {LECTURE: ROOM, PRACTICE: TEACHER}),
]

def bulletin(text):
    return dict(id=100001, owner_id=OWNER, date=STAMP, text=text)


class IncomingBulletins(unittest.TestCase):
    def test_exact_calendar_and_source_on_first_refresh(self):
        for text, changes in CASES:
            with self.subTest(text=text):
                post = bulletin(text)
                history, warnings = sync_history([], [post], None, PERIODS)
                journal = []
                rows, notices, links = apply_verified_changes(BASE, active_posts(history, PERIODS), PERIODS, journal=journal)
                self.assertFalse(warnings)
                self.assertFalse(notices, notices)
                self.assertEqual(links, [post_url(post)])
                expected = {r['id']: dict(r) for r in BASE}
                ids = []
                for row in expected.values():
                    change = changes.get((row['date'],row['time']))
                    if change:
                        row.update(change, changed=True, change_url=post_url(post))
                        ids.append(row['id'])
                self.assertEqual(len(ids), len(changes))
                self.assertEqual({r['id']: r for r in rows}, expected)
                self.assertEqual({event['lesson_id'] for event in journal}, set(ids))
                registry = build_registry(history, PERIODS, links, notices, journal, {})
                self.assertEqual((registry[0]['status'], registry[0]['lesson_ids']), ('applied', sorted(ids)))

    def test_conflicting_incomplete_and_unrelated_announcements(self):
        for text in (
            GROUP+NEW_ROOM.replace('3205','3999'), GROUP+NEW_TEACHER.replace('Нидерман','Несуществующий'),
            GROUP+NEW_TEACHER.replace('Челноковой','Нидерман'), GROUP+NEW_TEACHER.replace('VII пара','VII–VIII пары'),
            GROUP+NEW_TEACHER.replace('01.12','Если 01.12'), GROUP+NEW_ROOM.replace('VI пара',''),
            GROUP+'По сообщению от 01.12 лекция доц. Челноковой перенесена с VI пары на V пару.',
            GROUP+'лекция доц. Челноковой не перенесена с VI пары 01.12 на V пару 03.12.',
            'Для второй подгруппы:\n'+GROUP+NEW_ROOM,
            (GROUP+NEW_ROOM).replace('231','232'),
        ):
            with self.subTest(text=text):
                rows, notices, links = apply_verified_changes(BASE,[bulletin(text)],PERIODS)
                self.assertFalse(links)
                self.assertEqual({r['id']:r for r in rows}, {r['id']:r for r in BASE})
                self.assertEqual(len(notices), int('231' in text))

    def test_excel_catches_up_with_teacher_replacement(self):
        post = bulletin(GROUP+NEW_TEACHER)
        original = next(r for r in BASE if (r['date'],r['time'])==PRACTICE)
        reference = next(r for r in BASE if r['teacher']==TEACHER['teacher'])
        before = [original, reference]
        updated = [dict(original, teacher=TEACHER['teacher']), reference]
        first = apply_verified_changes(before,[post],PERIODS)
        second = apply_verified_changes(updated,[post],PERIODS,previous_base=before)
        third = apply_verified_changes(updated,[post],PERIODS,previous_base=updated,previous_schedule=second[0])
        self.assertTrue(first[2])
        self.assertEqual(first, second)
        self.assertEqual(second, third)

    def test_update_replays_edits_without_duplicate_or_stale_badge(self):
        config = json.loads((engine.ROOT/'semester.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data, docs = root/'data', root/'docs'
            data.mkdir(); docs.mkdir()
            (root/'semester.json').write_text(json.dumps(config))
            (data/'base.json').write_text(json.dumps(dict(group=engine.GROUP, semester=config, entries=BASE)))
            post = bulletin(GROUP+NEW_ROOM)
            feed = [[post], [post], [dict(post, edited=STAMP+60, text=GROUP+NEW_ROOM.replace('3304','3501'))],
                    [dict(post, edited=STAMP+120, text='#ИОЗ_232 — '+NEW_ROOM)]]
            snapshots = []
            with patch.multiple(engine, ROOT=root, DATA=data, DOCS=docs), \
                    patch.object(engine,'fetch_mail_xlsx',return_value=b'fixture'), \
                    patch.object(engine,'parse_xlsx',side_effect=lambda *a, **kw:(copy.deepcopy(BASE),[])), \
                    patch.object(engine,'fetch_vk_posts',side_effect=feed):
                for _ in feed:
                    engine.run()
                    snapshots.append(json.loads((docs/'schedule.json').read_text()))
            for snapshot, room in zip(snapshots, ['3304','3304','3501','3205']):
                row = next(r for r in snapshot['entries'] if (r['date'],r['time'])==LECTURE)
                self.assertEqual(row['room'], room)
                self.assertEqual(len(snapshot['change_history']), int(room!='3205'))
                self.assertEqual(row.get('change_url'), post_url(post) if room!='3205' else None)

    def test_unverified_revision_holds_previous_room_but_allows_verified_edit(self):
        config = json.loads((engine.ROOT/'semester.json').read_text())
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data,docs=root/'data',root/'docs'
            data.mkdir();docs.mkdir()
            (root/'semester.json').write_text(json.dumps(config))
            (data/'base.json').write_text(json.dumps(dict(group=engine.GROUP,semester=config,entries=BASE)))
            original=bulletin(GROUP+NEW_ROOM)
            revision=dict(original,edited=STAMP+60,text='#ИОЗ_231 — изменения на фото',attachments=[{'type':'photo'}])
            subsequent=dict(original,edited=STAMP+120,text=GROUP+NEW_ROOM.replace('3304','3501'))
            feeds=[[original],[revision],[original],[subsequent]]
            snapshots=[]
            with patch.multiple(engine,ROOT=root,DATA=data,DOCS=docs), \
                    patch.object(engine,'fetch_mail_xlsx',return_value=b'fixture'), \
                    patch.object(engine,'parse_xlsx',side_effect=lambda *a,**kw:(copy.deepcopy(BASE),[])), \
                    patch.object(engine,'fetch_vk_posts',side_effect=feeds):
                for _ in feeds:
                    engine.run()
                    snapshots.append(json.loads((docs/'schedule.json').read_text()))
            self.assertEqual([next(r['room'] for r in one['entries'] if (r['date'],r['time'])==LECTURE)
                              for one in snapshots],['3304','3304','3304','3501'])
            registry=[next(r for r in one['change_registry'] if r['post_id']==original['id']) for one in snapshots]
            self.assertEqual([r['status'] for r in registry],['applied','review','review','applied'])
            self.assertEqual([r['edited_at'] for r in registry],[0,STAMP+60,STAMP+60,STAMP+120])
            self.assertTrue(all(r['retained'] for r in registry[1:3]))
