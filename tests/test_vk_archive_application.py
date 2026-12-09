"""Archive-derived text applied to synthetic calendars, not historical ground truth."""
import unittest
from scripts.vk_reconcile import reconcile
from tests.test_vk_reconcile import lesson

class ArchiveApplicationTests(unittest.TestCase):
    def test_current_room_changes_only_one_matching_teacher(self):
        notice=dict(id=20268,owner_id=-70091881,date=1791290261,text=(
            '#ИОЗ_231 — сейчас занятие доц. Щулепниковой пройдёт в ауд. 3507'))
        row=lesson('2026-10-06','15:40','Доц. Щулепникова')
        other=lesson('2026-10-06','17:10','Доц. Иванова')
        amended,report=reconcile([row,other],notice)
        self.assertEqual(report['status'],'applicable',report)
        self.assertEqual(amended[0]['room'],'3507')
        self.assertEqual(amended[1],other)
        ambiguous=[row,dict(row,time='17:10'),other]
        amended,report=reconcile(ambiguous,notice)
        self.assertEqual(report['status'],'review')
        self.assertEqual(amended,ambiguous)

    def test_compound_appointment_and_cancellation_remain_atomic(self):
        notice=dict(id=19844,owner_id=-70091881,date=1774942115,text=(
            '#ИОЗ_231 — завтра занятия доц. Малхозовой пройдут на I-II парах. '
            'В среду 15.04 занятий не будет.'))
        base=[lesson('2026-04-01','09:00','Доц. Малхозова'),
              lesson('2026-04-15','15:40','Доц. Малхозова')]
        amended,report=reconcile(base,notice)
        self.assertEqual(report['status'],'review') # No verified grid for I-II.
        self.assertEqual(amended,base) # Do not cancel only half of this bulletin.

    def test_explicit_clock_can_confirm_existing_exam_without_changing_calendar(self):
        notice=dict(id=20090,owner_id=-70091881,date=1782117307,text=(
            '#ИОЗ_231 — завтра экзамен доц. Закирова начнётся в 13.00.'))
        row=dict(lesson('2026-06-23','13:00','Доц. Закиров'),kind='Экзамен',end='14:00')
        amended,report=reconcile([row],notice)
        self.assertEqual(report['status'],'confirmed',report)
        self.assertEqual(amended,[row])
        for base in [[],[dict(row,time='12:00')],[row,dict(row,parallel_id='p')],
                     [dict(row,kind='Лекция')],[dict(row,kind='Подготовка к экзамену')]]:
            amended,report=reconcile(base,notice)
            self.assertEqual(report['status'],'review')
            self.assertEqual(amended,base)

    def test_exam_room_change_does_not_change_lecture(self):
        notice = dict(id=20090, owner_id=-70091881, date=1782117307, text=(
            '#ИОЗ_231 — 23.06 назначен экзамен доц. Закирова на V паре, ауд. 3213.'))
        lecture = lesson('2026-06-23', '15:40', 'Доц. Закиров')
        rows, report = reconcile([lecture], notice)
        self.assertEqual(report['status'], 'review')
        self.assertEqual(rows, [lecture])
        exam = dict(lecture, kind='Экзамен')
        rows, report = reconcile([exam], notice)
        self.assertEqual(report['status'], 'applicable')
        self.assertEqual(rows[0]['room'], '3213')
