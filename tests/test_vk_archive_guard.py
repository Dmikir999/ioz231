"""Synthetic notices. No VK credentials or external calls."""
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

from scripts.domain import TZ
from scripts.vk_budget_guard import reconcile as check_history
from scripts.vk_cloudru import CloudReader, mask
from scripts.vk_first_check import classify, first_tick
from scripts.vk_gap_watch import compare
from scripts.vk_hybrid import evaluate, prepare, select
from scripts.vk_language import COMPOUND_REVIEW, parse_post
from scripts.vk_meter import Meter, QuotaExceeded
from scripts.vk_observation import public_receipt
from scripts.vk_reconcile import reconcile
from tests.test_vk_hybrid import Fake, POST, SLOTS

NOW = datetime(2026, 12, 14, 12, tzinfo=TZ)


def post(body):
    return dict(id=45, date=int(NOW.timestamp()), owner_id=-70091881,
                text='#ИОЗ_231 — ' + body)


class CompoundTests(unittest.TestCase):
    def evidence(self, body):
        item = post(body)
        result = parse_post(item)
        self.assertTrue(result['requires_review'])
        self.assertFalse(result['unparsed'])
        self.assertTrue(all(COMPOUND_REVIEW in op['text_issues'] for op in result['operations']))
        self.assertEqual(reconcile([], item)[1]['status'], 'review')
        return result['operations']

    def test_removal_is_not_three_cancellations(self):
        a,b = self.evidence('Убраны занятия доц. Иванова с понедельника 14.12 и добавлены в среды 16.12 и 23.12.')
        self.assertEqual((a['type'],a['source_dates']), ('cancel',['2026-12-14']))
        self.assertEqual((b['type'],b['destination_dates']), ('scheduled',['2026-12-16','2026-12-23']))

    def test_no_cross_product(self):
        a,b = self.evidence('В среду 16.12 на I-II парах в ауд. 101 пройдут занятия доц. Иванова, '
                            'а на III-IV парах в ауд. 203 занятия проф. Петрова.')
        self.assertEqual((a['destination_pairs'],a['rooms'],a['teachers']), ([1,2],['101'],['Иванова']))
        self.assertEqual((b['destination_pairs'],b['rooms'],b['teachers']), ([3,4],['203'],['Петрова']))

    def test_separate_move_without_teacher_inheritance(self):
        a,b = self.evidence('Занятия доц. Иванова перенесены с понедельника 14.12 на среду 16.12, '
                            'II-III пары, ауд. 123. А занятия с пятницы 18.12 перенесены на '
                            'вторник 22.12, III-IV пары, ауд. 456.')
        self.assertEqual(a['destination_dates'], ['2026-12-16'])
        self.assertEqual((b['source_dates'],b['teachers'],b['rooms']), (['2026-12-18'],[],['456']))

    def test_compensation_does_not_change_subgroup(self):
        rows = self.evidence('Перенесённые ранее занятия доц. Иванова во вторник 15.12 пройдут в другой '
                             'последовательности: I-II пары 3-я подгруппа и III-IV пары 4-я подгруппа. '
                             'У 4-й подгруппы на I-II парах в ауд. 456 пройдут компенсационные занятия асс. Петрова.')
        self.assertEqual([o['subgroup'] for o in rows],['подгруппа 3','подгруппа 4','подгруппа 4'])
        self.assertEqual(rows[2]['rooms'],['456'])

    def test_dated_rows_and_boundary(self):
        rows = self.evidence('16.12 (среда):\nI пара - занятие (лк) проф. Иванова, ауд. 123\n'
                             'II пара - лекция доц. Петрова в рамках курса «Курс», в ауд. 234')
        self.assertEqual([o['rooms'] for o in rows],[['123'],['234']])
        crossed = parse_post(post('16.12 (среда):\n#ИОЗ_232 — I пара - занятие (лк) проф. Иванова, ауд. 123'))
        self.assertFalse(any(o.get('destination_dates') for o in crossed['operations']))

    def test_undated_source_not_invented(self):
        row, = self.evidence('Зачёт доц. Иванова перенесён на 23.12.')
        self.assertFalse(row['source_dates'])

    def test_relative_transfer_and_pending(self):
        row, = self.evidence('Завтрашние занятия доц. Иванова перенесены на среду 23.12')
        self.assertEqual(row['source_dates'],['2026-12-15'])
        pending, = self.evidence('16.12 (среда) пара доц. Иванова перенесена. О дате переноса сообщим позже')
        self.assertEqual(pending['type'],'pending')
        self.assertFalse(pending['destination_dates'])

    def test_practice_cancellation_is_a_separate_event(self):
        a,b = self.evidence('Занятия проф. Иванова пройдут в среду 16.12, II-III пары, ауд. 101. '
                            'В пятницу 18.12 практического занятия не будет.')
        self.assertEqual((a['type'],b['type']),('scheduled','cancel'))
        self.assertEqual((b['source_dates'],b['teachers'],b['rooms']),(['2026-12-18'],[],[]))

    def test_short_subgroup_applies_only_to_first_arm(self):
        a,b = self.evidence('В среду 16.12 на II-III парах пройдут занятия доц. Иванова для 3 п/г '
                            'в ауд. 101, а на IV-V парах занятия проф. Петрова.')
        self.assertEqual((a['subgroup'],a['rooms']),('подгруппа 3',['101']))
        self.assertEqual((b['subgroup'],b['rooms']),(None,[]))

    def test_qualification_cannot_be_dropped(self):
        for suffix in (' кроме подгруппы 2', ' если будет свободна аудитория', ' не подтверждено'):
            parsed = parse_post(post('Убраны занятия доц. Иванова с понедельника 14.12 и добавлены в среды 16.12'+suffix))
            self.assertFalse(any(COMPOUND_REVIEW in o['flags'] for o in parsed['operations']))


class GuardTests(unittest.TestCase):
    def test_lost_cache_or_cancelled_job(self):
        now = datetime.now(TZ)
        run = dict(id=1, run_attempt=1, run_started_at=now.isoformat(), updated_at=now.isoformat())
        state = {}
        check_history(state,'shadow',[run,dict(run,id=2)],'2:1',now)
        with self.assertRaises(QuotaExceeded):
            Meter('shadow',state).reserve(b'x',1)
        self.assertNotIn('day',state['_usage'])

    def test_no_spurious_charge_for_accounted_job(self):
        now = datetime.now(TZ)
        run = dict(id=1, run_attempt=1, run_started_at=now.isoformat(), updated_at=now.isoformat())
        state = {}
        check_history(state,'control',[run],'1:1',now)
        check_history(state,'control',[run,dict(run,id=2)],'2:1',now)
        Meter('control',state).reserve(b'x',1)
        self.assertEqual(state['_usage']['day']['calls'],1)
        with self.assertRaises(ValueError):
            check_history(state,'control',[run],'3:1',now)

    def test_masking_and_unknown_surname(self):
        self.assertIsNone(mask('Связь через Иванова', []))
        text,tags=mask('проф. Иванова, доц. Петрова example.ru/path public17',[])
        self.assertEqual(len(set(tags.values())),2)
        self.assertNotRegex(text,'Иванова|Петрова|example|public17')

    def test_no_cloud_for_organizational_post(self):
        self.assertFalse(select([post('Списки подгрупп опубликованы по ссылке.')],supported_only=True))

    def test_revalidate_recovered_checkpoint(self):
        prepared = prepare(POST)
        wrong = [list(SLOTS[0])]
        wrong[0][5] = ['T9']
        with self.assertRaises(ValueError):
            evaluate(prepared,Fake(),checkpoint={'first':wrong})

    @patch.dict('os.environ', CLOUD_RU_API_KEY='test-only')
    @patch('scripts.vk_cloudru.HTTPSConnection')
    def test_service_errors_are_reserved(self, conn):
        for code in (401,403,429,500,502,503,504):
            conn.return_value.getresponse.return_value.status = code
            state = {}
            with self.assertRaises(OSError):
                CloudReader(Meter('shadow',state)).complete('test',{},10)
            self.assertEqual(state['_usage']['month']['unknown'],1)

    def test_all_groups_gap_watch(self):
        for group in ('ИОЗ-231','ИОЗ-232','ИЯЗ-231'):
            snap=dict(group=group,vk_ok=True,vk_checked_at=NOW.isoformat(),change_registry=[])
            rows=compare([dict(post(''),text=group+' — убраны занятия.')],snap,NOW+timedelta(hours=1),group)
            self.assertEqual([r['group'] for r in rows],[group])
            self.assertNotIn('reason',rows[0])

    def test_five_minute_cron(self):
        self.assertEqual(first_tick(int(NOW.timestamp())),int(NOW.timestamp())+120)

    def test_public_evidence_is_blind_and_still_scorable(self):
        entry=dict(group='ИОЗ-231',date='2026-12-14',time='11:00',end='12:30',subject='Курс',
                   teacher='Иванова',room='321',kind='Практика',cancelled=False)
        label=dict(id=45,in_scope=True,days={entry['date']:[entry]},effects=[])
        schedule=dict(source_live=True,vk_ok=True,entries=[entry],change_history=[],
                      change_registry=[dict(post_id=45,status='confirmed',edited_at=0,reason='Иванова')])
        receipt=public_receipt(dict(schedule=schedule,originals=[post('Иванова')],started='',revision='',
                                    wall_checked=True,excel_live=True,code_tree='',trigger='schedule',attempt=1))
        self.assertNotRegex(str(receipt),'Иванова|Курс|teacher|reason')
        self.assertEqual(classify(label,receipt['schedule']),'correct_automatic')
        entry['room']='123'
        self.assertEqual(classify(label,receipt['schedule']),'incorrect_automatic')
