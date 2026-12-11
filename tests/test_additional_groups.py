import tempfile
import unittest
from pathlib import Path
from datetime import date, datetime
from unittest.mock import patch
from scripts.domain import TZ
from scripts.group_context import GroupContext, DEFAULT_CONTEXT
from scripts.additional_groups import plan_groups
from scripts.import_plan import WallCheck
from scripts.storage import write_snapshots, read_json
from scripts.vk_source import OWNER, sync_history, active_posts
from scripts.vk_production import apply_verified_changes

PERIODS=[(date(2026,11,1),date(2026,12,30))]
SOURCE='https://cloud.mail.ru/public/TKBt/bHWaZqMQA'
CONFIG={'source':SOURCE,'periods':[[a.isoformat(),b.isoformat()] for a,b in PERIODS]}
NOW=datetime(2026,11,26,12,tzinfo=TZ)
def row(group):
    return dict(group=group,id=group+'-test',date='2026-11-26',time='18:40',end='20:00',
                teacher='Доц. И.А. Нидерман',subject='История',kind='Лекция',room='3406',source='base')
def post(text, ident=999):
    return dict(id=ident,owner_id=OWNER,date=int(NOW.timestamp()),text=text)
def extract(blob,group,periods):
    return [row(group)],GroupContext(group,DEFAULT_CONTEXT.pairs),'sheet'
class AdditionalGroupsTests(unittest.TestCase):
    def test_shared_wall_is_scoped_and_group_cache_isolated(self):
        notice=post('#ИОЗ_232 — сегодня занятие доц. Нидерман на VII паре пройдёт в ауд. 3509.\n#ИЯЗ-231 — сегодня занятие доц. Нидерман на VII паре пройдёт в ауд. 3213.')
        wall=WallCheck([],[],True,True,None,[],[],[notice],[])
        with tempfile.TemporaryDirectory() as d, patch('scripts.additional_groups.extract_group',side_effect=extract) as parser:
            root=Path(d)
            files=plan_groups(root,CONFIG,SOURCE,PERIODS,NOW,b'workbook',wall,required=True,force=True)
            self.assertEqual(parser.call_count,2)
            write_snapshots(files)
            for group,slug,room in [('ИОЗ-232','ioz232','3509'),('ИЯЗ-231','iyaz231','3213')]:
                data=read_json(root/'docs'/'schedules'/(slug+'.json'),{})
                self.assertEqual(data['group'],group)
                self.assertEqual(data['entries'][0]['room'],room)
                self.assertEqual(data['entries'][0]['group'],group)
                self.assertEqual(len(data['applied_change_links']),1)
            offline=WallCheck([],[],False,False,None,[],[],[],[])
            saved=plan_groups(root,CONFIG,SOURCE,PERIODS,NOW,None,offline,force=True)
            write_snapshots(saved)
            for slug,room in [('ioz232','3509'),('iyaz231','3213')]:
                data=read_json(root/'docs'/'schedules'/(slug+'.json'),{})
                self.assertEqual(data['entries'][0]['room'],room)
                self.assertFalse(data['source_live'])
                self.assertFalse(data['vk_ok'])
    def test_no_initial_snapshot_without_both_sources(self):
        with tempfile.TemporaryDirectory() as d, patch('scripts.additional_groups.extract_group',side_effect=extract):
            wall=WallCheck([],[],False,False,None,[],[],[],[])
            root=Path(d)
            self.assertEqual(plan_groups(root,CONFIG,SOURCE,PERIODS,NOW,b'workbook',wall),[])
            with self.assertRaises(RuntimeError):
                plan_groups(root,CONFIG,SOURCE,PERIODS,NOW,b'workbook',wall,required=True)
    def test_unrelated_and_compensatory_notices(self):
        context=GroupContext('ИОЗ-232',DEFAULT_CONTEXT.pairs)
        rows=[row(context.group)]
        history,_=sync_history([], [post('#ИОЗ_231 — сегодня занятия доц. Нидерман на VII паре не будет.'),post('#ИОЗ_232 — компенсационного занятия доц. Нидерман сегодня не будет.',1000)],lambda _:[],PERIODS,context=context)
        self.assertEqual([p['id'] for p in active_posts(history,PERIODS,context=context)],[1000])
        result,notices,links=apply_verified_changes(rows,history,PERIODS,context=context)
        self.assertEqual(result,rows)
        self.assertFalse(links)
        self.assertTrue(notices)

    def test_fourth_pair_and_inflected_teacher_are_group_specific(self):
        for group,start in [('ИОЗ-232','14:20'),('ИЯЗ-231','14:10')]:
            context=GroupContext(group,{4:(start,'15:30'),**DEFAULT_CONTEXT.pairs})
            base=[dict(row(group),time=start,end='15:30',teacher='Доц. В.В. Шаповал')]
            bulletin=post(f'#{group} — сегодня занятие доц. Шаповала на IV паре пройдёт в ауд. 3509.')
            result,notices,links=apply_verified_changes(base,[bulletin],PERIODS,context=context)
            self.assertEqual(result[0]['room'],'3509')
            self.assertEqual(len(links),1)
            self.assertFalse(notices)
            mismatch=GroupContext(group,{4:('14:10' if start=='14:20' else '14:20','15:30'),**DEFAULT_CONTEXT.pairs})
            result,notices,links=apply_verified_changes(base,[bulletin],PERIODS,context=mismatch)
            self.assertEqual(result,base)
            self.assertFalse(links)

    def test_primary_history_failure_does_not_block_independent_groups(self):
        wall=WallCheck([],[],False,False,None,[],[],[post('#ИОЗ-232 — сегодня занятие доц. Нидерман на VII паре пройдёт в ауд. 3509.')],[],True)
        with tempfile.TemporaryDirectory() as d, patch('scripts.additional_groups.extract_group',side_effect=extract):
            files=plan_groups(Path(d),CONFIG,SOURCE,PERIODS,NOW,b'workbook',wall,required=True,force=True)
            data={p.name:v for p,v in files if p.parent.name=='schedules'}
            self.assertEqual(data['ioz232.json']['entries'][0]['room'],'3509')
            self.assertEqual(data['iyaz231.json']['entries'][0]['room'],'3406')

    def test_one_group_import_failure_preserves_its_snapshot_without_blocking_peer(self):
        wall=WallCheck([],[],True,True,None,[],[],[],[])
        def one_group(blob,group,periods):
            if group=='ИОЗ-232':raise ValueError('broken column')
            return extract(blob,group,periods)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch('scripts.additional_groups.extract_group',side_effect=extract):
                write_snapshots(plan_groups(root,CONFIG,SOURCE,PERIODS,NOW,b'workbook',wall,required=True,force=True))
            with patch('scripts.additional_groups.extract_group',side_effect=one_group):
                files=plan_groups(root,CONFIG,SOURCE,PERIODS,NOW,b'workbook',wall,force=True)
                write_snapshots(files)
            first=read_json(root/'docs'/'schedules'/'ioz232.json',{})
            second=read_json(root/'docs'/'schedules'/'iyaz231.json',{})
            self.assertFalse(first['source_live'])
            self.assertTrue(second['source_live'])
            self.assertEqual(first['entries'],[row('ИОЗ-232')])
