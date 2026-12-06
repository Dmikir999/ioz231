import unittest
from datetime import datetime
from scripts.engine import TZ
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile

STAMP=int(datetime(2026,11,26,12,tzinfo=TZ).timestamp())
def post(text):
    return {'id':999,'owner_id':-70091881,'date':STAMP,'text':text}
def lesson(day,time,teacher='Доц. И.А. Нидерман'):
    return dict(group='ИОЗ-231',date=day,time=time,end='',teacher=teacher,subject='История',kind='Лекция',room='3406')

class ContextTests(unittest.TestCase):
    def test_teacher_and_room_change_is_atomic_across_slots(self):
        notice = post('#ИОЗ_231 — в среду 08.04 на V-VI парах пройдут занятия доц. Челноковой '
                      'вместо занятий проф. Исакова, ауд. 3213.')
        notice['date'] = 1774000000
        source = lesson('2026-04-08', '15:40', 'Проф. Исаков')
        second = dict(source, time='17:10')
        evidence = lesson('2026-04-10', '18:40', 'Доц. Челнокова')
        result, report = reconcile([source, second, evidence], notice)
        self.assertEqual(report['status'], 'applicable')
        for row in result[:2]:
            self.assertEqual((row['teacher'], row['room']), ('Доц. Челнокова', '3213'))
            self.assertEqual((row['previous_teacher'], row['previous_room']), ('Проф. Исаков', '3406'))
        self.assertEqual(result[2], evidence)
        for base in ([source, evidence], [source, dict(second, teacher='Доц. Иванов'), evidence],
                     [source, second, dict(evidence, subject='Философия')],
                     [source, second, evidence, dict(second, parallel_id='p')]):
            result, report = reconcile(base, notice)
            self.assertEqual(report['status'], 'review')
            self.assertEqual(result, base)

    def test_date_only_transfer_uses_observed_excel_slots(self):
        notice = post('#ИОЗ_231 — занятия ст.пр. Водолазова перенесены с субботы 28.03 на субботу 23.05.')
        stamp = notice['date'] = 1774350000
        source = lesson('2026-03-28', '15:40', 'Ст.пр. Д.М. Водолазов')
        second = dict(source, time='17:10')
        later = [dict(source, date='2026-05-23', time='18:40', end='20:00'),
                 dict(second, date='2026-05-23', time='20:10', end='21:30')]
        timeline = [(stamp-60, [source, second]), (stamp+60, later)]
        rows, result = reconcile(later, notice, excel_history=timeline)
        self.assertEqual(result['status'], 'applicable')
        self.assertEqual([(r['time'], r['previous_time']) for r in rows],
                         [('18:40', '15:40'), ('20:10', '17:10')])
        for base, history in (([source, second], ()), (later, ()),
                              (later, [(stamp-120, [source, second]), (stamp-60, later), (stamp+60, later)]),
                              (later, [(stamp-60, [source, second, later[0]]), (stamp+60, later)])):
            rows, result = reconcile(base, notice, excel_history=history)
            self.assertEqual(result['status'], 'review')
            self.assertEqual(rows, base)

    def test_fourth_slot_requires_date_and_interval_from_group_sheet(self):
        notice = post('#ИОЗ_231 — в пятницу 03.04 на IV-V парах пройдут занятия доц. Челноковой '
                      'вместо занятий проф. Ершовой, ауд. 3213.')
        notice['date'] = 1774000000
        early = dict(lesson('2026-04-03', '14:20', 'Проф. Ершова'), end='15:30')
        fifth = dict(early, time='15:40', end='17:00')
        evidence = lesson('2026-04-10', '18:40', 'Доц. Челнокова')
        base = [early, fifth, evidence]
        rows, result = reconcile(base, notice)
        self.assertEqual(result['status'], 'applicable')
        self.assertEqual([r['room'] for r in rows], ['3213', '3213', '3406'])
        for changes in (dict(time='14:10'), dict(end='15:40'), dict(date='2026-04-04')):
            base = [dict(early, **changes), fifth, evidence]
            rows, result = reconcile(base, notice)
            self.assertEqual(result['status'], 'review')
            self.assertEqual(rows, base)

    def test_room_for_quoted_subject_without_slot(self):
        notice = post('#ИОЗ_231 — завтра занятия по "Английскому языку" пройдут в ауд. 3604.')
        course = dict(lesson('2026-11-27', '17:10'), subject='Английский язык')
        other = dict(course, time='18:40', subject='Английский язык в школе')
        result, report = reconcile([course, other], notice)
        self.assertEqual(report['status'], 'applicable')
        self.assertEqual([r['room'] for r in result], ['3604', '3406'])
        for base in ([other], [course, dict(course, time='18:40')], [dict(course, parallel_id='p')]):
            result, report = reconcile(base, notice)
            self.assertEqual(report['status'], 'review')
            self.assertEqual(result, base)

    def test_infer_source_slot(self):
        base=[lesson('2026-12-11','20:10')]
        result,report=reconcile(base,post('#ИОЗ_231 — занятие доц. Нидерман перенесено с пятницы 11.12 на пятницу 27.11, VII пара.'))
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual((result[0]['date'],result[0]['time'],result[0]['previous_time']),('2026-11-27','18:40','20:10'))
        self.assertEqual(base[0]['date'],'2026-12-11')
    def test_do_not_guess_source(self):
        base=[lesson('2026-12-11','18:40'),lesson('2026-12-11','20:10')]
        result,report=reconcile(base,post('#ИОЗ_231 — занятие доц. Нидерман перенесено с пятницы 11.12 на пятницу 27.11, VII пара.'))
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)
    def test_confirmation_existing_slot(self):
        base=[lesson('2026-11-27','18:40')]
        result,report=reconcile(base,post('#ИОЗ_231 — занятие доц. Нидерман пройдёт 27.11 на VII паре, ауд. 3205.'))
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(result[0]['room'],'3205')
    def test_no_invented_new_lesson(self):
        base=[lesson('2026-11-27','18:40')]
        result,report=reconcile(base,post('#ИОЗ_231 — занятие доц. Нидерман пройдёт 27.11 на VIII паре.'))
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)
    def test_group_scope(self):
        base=[lesson('2026-11-27','18:40')]
        result,report=reconcile(base,post('#ИОЗ_232 — занятие доц. Нидерман пройдёт 27.11 на VII паре.'))
        self.assertEqual(report['status'],'irrelevant')
        self.assertEqual(result,base)
    def test_wrong_weekday(self):
        base=[lesson('2026-12-11','20:10')]
        result,report=reconcile(base,post('#ИОЗ_231 — занятие доц. Нидерман перенесено с пятницы 11.12 на субботу 27.11, VII пара.'))
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)
    def test_no_conflict(self):
        base=[lesson('2026-12-11','20:10'),lesson('2026-11-27','18:40',teacher='Доц. А.Ю. Челнокова')]
        result,report=reconcile(base,post('#ИОЗ_231 — занятие доц. Нидерман перенесено с 11.12 на 27.11, VII пара.'))
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)
    def test_unknown_pair_time(self):
        base=[lesson('2026-12-11','20:10')]
        result,report=reconcile(base,post('#ИОЗ_231 — занятие доц. Нидерман перенесено с 11.12 на 27.11, III пара.'))
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)
    def test_bare_group_and_instead(self):
        p=post('ВНИМАНИЕ! #РУЛ_26\nГруппу РУЛ-261\n27.11 (пятница) занятие доц. Нидерман пройдет на VII паре (вместо VIII)')
        r=parse_post(p)
        self.assertFalse(r['requires_review'],r)
        op=r['operations'][0]
        self.assertEqual((op['groups'],op['source_pairs'],op['source_date'],op['destination_pairs']),(['РУЛ-261'],[8],'2026-11-27',[7]))
    def test_qualified_group_scope_survives_continuation(self):
        p=post('#ИОЗ_231, подгруппа 2, #ИОЗ_232 — занятие доц. Нидерман пройдёт 27.11 на VII паре.\n'
               'Занятие доц. Нидерман пройдёт 27.11 на VIII паре.')
        ops=parse_post(p)['operations']
        target=[o for o in ops if 'ИОЗ-231' in o['groups']]
        self.assertEqual(len(target),2)
        self.assertTrue(all(o['subgroup']=='подгруппа 2' for o in target))
        base=[lesson('2026-11-27','18:40'),lesson('2026-11-27','20:10')]
        result,report=reconcile(base,p)
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_inline_subgroup_not_promoted_to_whole_group(self):
        for scope in ('подгруппа 2','для 2-й подгруппы','для одной подгруппы'):
            with self.subTest(scope=scope):
                p=post('#ИОЗ_231 — занятие доц. Нидерман '+scope+' перенесено с VIII пары 11.12 на VII пару 27.11.')
                base=[lesson('2026-12-11','20:10')]
                result,report=reconcile(base,p)
                self.assertEqual(report['status'],'review')
                self.assertEqual(result,base)

    def test_other_group_qualifier_does_not_block_target(self):
        p=post('#ИОЗ_232, подгруппа 2, #ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.')
        result,report=reconcile([lesson('2026-12-11','20:10')],p)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(result[0]['date'],'2026-11-27')

    def test_explicit_pair_abbreviation(self):
        p=post('#ИОЗ_231 — занятие доц. Нидерман переносится с VIII п. 11.12 на VII п. 27.11.')
        result,report=reconcile([lesson('2026-12-11','20:10')],p)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(result[0]['time'],'18:40')

    def test_abbreviated_pair_range(self):
        p=post('#ИОЗ_231 — занятия доц. Нидерман перенесены с VII–VIII п. 11.12 на V–VI п. 27.11.')
        op=parse_post(p)['operations'][0]
        self.assertEqual(op['source_pairs'],[7,8])
        self.assertEqual(op['destination_pairs'],[5,6])

    def test_tentative_transfer_requires_review(self):
        for qualifier in ('предварительно','ориентировочно','возможно'):
            p=post('#ИОЗ_231 — занятие доц. Нидерман '+qualifier+' перенесено с VIII пары 11.12 на VII пару 27.11.')
            base=[lesson('2026-12-11','20:10')]
            result,report=reconcile(base,p)
            self.assertEqual(report['status'],'review',report)
            self.assertEqual(result,base)

    def test_year_boundary(self):
        from datetime import date
        p=post('#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 29.12 на VII пару 12.01.')
        p['date']=int(datetime(2026,12,28,12,tzinfo=TZ).timestamp())
        base=[lesson('2026-12-29','20:10')]
        result,report=reconcile(base,p,[(date(2026,12,1),date(2027,1,31))])
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(result[0]['date'],'2027-01-12')
        result,report=reconcile(base,p,[(date(2026,12,1),date(2026,12,31))])
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_date_validation_and_relative_dates(self):
        from scripts.vk_language import date_values
        stamp=int(datetime(2028,2,28,23,30,tzinfo=TZ).timestamp())
        self.assertEqual(date_values('завтра',stamp),['2028-02-29'])
        self.assertEqual(date_values('29 февраля',stamp),['2028-02-29'])
        self.assertEqual(date_values('01.01.27',stamp),['2027-01-01'])
        for invalid in ('31 ноября','31.11','29.02.2027'):
            with self.assertRaises(ValueError):date_values(invalid,stamp)

    def test_multiple_room_clauses(self):
        r=parse_post(post('Изменение аудиторий на пятницу, 27 ноября:\n#ИОЗ_231 — занятия доц. Нидерман в ауд. 3407, занятия доц. Челноковой в ауд. 3205.'))
        self.assertFalse(r['requires_review'],r)
        self.assertEqual([x['rooms'] for x in r['operations']],[['3407'],['3205']])
    def test_numbered_cancellation_single_group(self):
        base=[lesson('2026-11-27','18:40'),lesson('2026-11-27','20:10')]
        result,report=reconcile(base,post('#ИОЗ_231 — VII пара 27.11 отменена.'))
        self.assertEqual(report['status'],'applicable',report)
        self.assertTrue(result[0]['cancelled'])
        self.assertFalse(result[1].get('cancelled',False))

    def test_numbered_cancellation_multiple_groups_rejected(self):
        base=[lesson('2026-11-27','18:40')]
        result,report=reconcile(base,post('#ИОЗ_231, #ИОЗ_232 — VII пара 27.11 отменена.'))
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_numbered_cancellation_parallel_rejected(self):
        base=[dict(lesson('2026-11-27','18:40'),parallel_id='p')]
        result,report=reconcile(base,post('#ИОЗ_231 — VII пара 27.11 отменена.'))
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_tentative_heading_blocks_transfer(self):
        base=[lesson('2026-12-11','20:10')]
        result,report=reconcile(base,post('Предварительно:\n#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары 11.12 на VII пару 27.11.'))
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_negated_cancellation_is_not_cancellation(self):
        base=[lesson('2026-11-27','18:40')]
        result,report=reconcile(base,post('#ИОЗ_231 — VII пара 27.11 не отменена.'))
        self.assertEqual(report['status'],'review')
        self.assertEqual(result,base)

    def test_exact_subject_room_change(self):
        base=[lesson('2026-11-27','18:40')]
        p=post('Изменение аудиторий 27.11:\n#ИОЗ_231 — дисциплина «История», VII пара, ауд. 3205.')
        result,report=reconcile(base,p)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(result[0]['room'],'3205')

if __name__=='__main__':unittest.main()
