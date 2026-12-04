"""Manually read labels independent from parser output."""
import json
import unittest
from pathlib import Path
from scripts.vk_language import parse_post

DATA=Path(__file__).with_name('vk_fresh_holdout.json')
def case(t,g,n,src='',sp=(),dst='',dp=(),r='',clock=()):
    return (t,g,n,src,tuple(sp),dst,tuple(dp),r,tuple(clock))
def tr(g,n,s,d,*pair):
    return case('transfer',g,n,s,dst=d,dp=pair)
def sc(g,n,d,*pair):
    return case('scheduled',g,n,dst=d,dp=pair)
def room(g,n,d,r):
    return case('room',g,n,d,r=r)
LABELS={
20480:[room('ИСТОБЩ-263','Закирова','11-30','3213')],
20481:[case('cancel','ИЯЗ-241','Черных','12-01')],
20482:[room('ИСТОБЩ-263','Сахаровой','12-01','3305'),room('ИОЗ-252.3','Башиловой','12-01','3405')],
20483:[case('cancel','ЗФАН-24','Захаровой','12-01',[4],clock=('14:10','15:30'))],
20486:[tr('ЗФАН-242.3','Черных','12-03','12-24',5),
       tr('ЗФАН-23','Черных','12-02','12-22',5,6,7),tr('ЗФАН-23','Яковлевой','12-02','12-22',6,7),
       tr('ЗФАН-231.2','Черных','12-22','12-11',7,8)],
20488:[room('ИСТ-251','Комбаева','12-02','3603'),room('ИЯЗ-241','Питько','12-02','3603'),
       room('ИСТОБЩ-263','Жукоцкой','12-02','3603'),room('ИСТОБЩ-261','Набокиной','12-02','3605'),
       room('ИСТОБЩ-262','Набокиной','12-02','3606'),room('РЛ-251.2','Несериной','12-02','3407'),
       room('ИСТ-231','Ерназарова','12-02','3407')],
20491:[tr('ЗФАН-242.3','Захаровой','12-01','12-12',5)],
20492:[tr('РЛ-251','Калашникова','12-05','12-23',2),tr('РЛ-251','Чудиной','12-05','12-23',3),
       sc('РЛ-251.2','Захаровой','12-16',3),tr('РЛ-252','Калашникова','12-05','12-23',1),
       tr('РЛ-252','Чудиной','12-05','12-23',4),tr('РЛ-252','Кожевникова','12-23','12-16',3),
       sc('РЛ-252.4','Захаровой','12-16',1),tr('ФМК-251','Калашникова','12-05','12-04',4),
       sc('ФМК-251','Башиловой','12-05',2,3),sc('УЧФИЛ-261','Кириллова','12-16',4),
       sc('УЧФИЛ-261','Кожевникова','12-16',1),sc('УЧФИЛ-262','Закирова','12-16',1),
       sc('УЧФИЛ-262.5','Щербаковой','12-16',3,4)],
20493:[room('РУЛ-262.5|ИОЗ-242.5','Пыхтиной','12-03','3606'),
       room('ЗФАН-251.1','Тарапаты','12-03','3507'),room('ЗФАН-231.2','Черных','12-03','3603')],
20497:[tr('РЛ-25','Лапутиной','12-04','12-26',1,2,3,4),tr('РЛ-25','Янбухтиной','12-04','12-26',3,4)],
20498:[tr('ЗФАН-242.3','Ковальчук','12-25','12-08|12-22',2)],
20499:[room('ИОЗ-25|ИЯЗ-251','Васильева','12-04','3603'),room('ИЯЗ-241','Борисовой','12-04','3306'),
       room('ИОЗ-251.1','Биляловой','12-04','3421')],
}

def short_dates(dates):
    return '|'.join(d[5:] for d in dates)

def run():
    posts=json.loads(DATA.read_text())
    assert {p['id'] for p in posts}==set(LABELS)
    result=[]
    for p in posts:
        expect=LABELS[p['id']]
        report=parse_post(p)
        actual=[case(o['type'],'|'.join(o['groups']),'|'.join(o['teachers']),short_dates(o['source_dates']),
                     o['source_pairs'],short_dates(o['destination_dates']),o['destination_pairs'],
                     '|'.join(o['rooms']),o.get('source_time_interval',o['source_times'])) for o in report['operations']]
        passes=actual==expect and not report['unparsed']
        if p['id']==20498:
            passes=passes and report['operations'][0].get('destination_assignments')==[
                {'date':'2026-12-08','pairs':[2]},{'date':'2026-12-22','pairs':[2]}]
        result.append(dict(id=p['id'],passes=passes,expected=expect,actual=actual,
                           flags=[o['flags'] for o in report['operations']],unparsed=report['unparsed']))
    return result
class FreshHoldoutTests(unittest.TestCase):
    def test_exact_fields_for_39_manually_labeled_statements(self):
        results=run()
        self.assertEqual(len(results),12)
        self.assertEqual(sum(len(x['expected']) for x in results),39)
        self.assertFalse([x for x in results if not x['passes']])

    def test_exact_cancellation_window_requires_verified_slot_and_end(self):
        from scripts.vk_reconcile import reconcile
        from tests.test_vk_reconcile import lesson,post
        entry=lesson('2026-12-01','17:10','Доц. М.В. Захарова')
        text='#ИОЗ_231 — 1 декабря с 17.10 по {} (6 пара) занятий у Захаровой М.В. не будет.'
        rows,report=reconcile([entry],post(text.format('18.30')))
        self.assertEqual(report['status'],'applicable',report)
        self.assertTrue(rows[0]['cancelled'])
        rows,report=reconcile([entry],post(text.format('18.20')))
        self.assertEqual(report['status'],'review',report)
        self.assertEqual(rows,[entry])
