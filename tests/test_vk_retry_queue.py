"""Operational tests of pending text changes through the normal importer."""
from contextlib import nullcontext
from datetime import datetime
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import engine
from tests.test_vk_production import row


class QueueImporterTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.data,self.docs=self.root/'data',self.root/'docs'
        self.data.mkdir()
        self.docs.mkdir()
        self.config=json.loads((engine.ROOT/'semester.json').read_text())
        self.base_row=dict(row('2026-11-27','18:40','lesson'),room='3406',source='base')
        self.original=[self.base_row]
        (self.root/'semester.json').write_text(json.dumps(self.config))
        self.base={'group':engine.GROUP,'entries':self.original,'semester':self.config}
        (self.data/'base.json').write_text(json.dumps(self.base))
        self.old={'schema_version':1,'group':engine.GROUP,'status':'ok','entries':self.original,
                  'periods':self.config['periods'],'source':self.config['source']}
        (self.docs/'schedule.json').write_text(json.dumps(self.old))
        self.stamp=int(datetime(2026,11,26,12,tzinfo=engine.TZ).timestamp())

    def bulletin(self, room='3407', teacher='Нидерман', edited=0, ident=300):
        return {'id':ident,'owner_id':-70091881,'date':self.stamp,'edited':edited,
                'text':f'#ИОЗ_231 — занятия доц. {teacher} 27.11 пройдут в ауд. {room}.',
                'attachments':[]}

    def run_import(self, posts=(), rows=None, failure=None,*, real_vk=False):
        opts={'side_effect':OSError('offline')} if failure=='excel' else {'return_value':b'fixture'}
        vk={'side_effect':OSError('offline')} if failure=='vk' else {'return_value':posts}
        with patch.multiple(engine,ROOT=self.root,DATA=self.data,DOCS=self.docs),              patch.object(engine,'fetch_mail_xlsx',**opts),              patch.object(engine,'parse_xlsx',return_value=(self.original if rows is None else rows,[])),              (nullcontext() if real_vk else patch.object(engine,'fetch_vk_posts',**vk)), \
             patch.object(engine,'fetch_known_posts',return_value=[]):
            engine.run()
        return json.loads((self.docs/'schedule.json').read_text())

    def test_complete_snapshots_match_reference_importer(self):
        reference = json.loads(Path(__file__).with_name('import_reference.json').read_text())
        self.config = reference['semester']
        self.base['semester'] = self.config
        self.old.update(source=self.config['source'], periods=self.config['periods'])
        (self.root/'semester.json').write_text(json.dumps(self.config))
        (self.data/'base.json').write_text(json.dumps(self.base))
        (self.docs/'schedule.json').write_text(json.dumps(self.old))

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(1796335200, tz)

        with patch.object(engine, 'datetime', Clock):
            pending = self.bulletin(teacher='Челноковой')
            self.assertEqual(self.run_import([pending]), reference['snapshots']['pending'])
            self.assertEqual(self.run_import([], failure='vk'), reference['snapshots']['offline'])
            edited = self.bulletin(edited=self.stamp + 10)
            self.assertEqual(self.run_import([edited]), reference['snapshots']['resolved'])

    def test_exact_excel_update_retries_waiting_post_and_clears_queue(self):
        post=self.bulletin(teacher='Челноковой')
        pending=self.run_import([post])
        first,=pending['vk_retry_queue']
        self.assertEqual(first['status'],'review')
        self.assertIn('Excel',first['reason'])
        self.assertEqual(first['post_id'],post['id'])
        self.assertEqual(pending['entries'][0]['room'],'3406')
        self.assertEqual(self.run_import([post])['vk_retry_queue'],[first])
        corrected=[dict(self.base_row,teacher='Доц. А.Ю. Челнокова')]
        recovered=self.run_import([post],rows=corrected)
        self.assertEqual(recovered['vk_retry_queue'],[])
        self.assertEqual(recovered['entries'][0]['room'],'3407')
        self.assertEqual(len(recovered['change_history']),1)
        self.assertEqual(recovered['change_history'][0]['post_id'],post['id'])

    def test_post_edit_is_retried_without_extra_changes(self):
        post=self.bulletin(teacher='Челноковой')
        before=self.run_import([post])
        self.assertEqual(len(before['vk_retry_queue']),1)
        edited=self.bulletin(edited=self.stamp+10)
        after=self.run_import([edited])
        self.assertEqual(after['vk_retry_queue'],[])
        self.assertEqual(after['entries'][0]['room'],'3407')
        journal,=after['change_history']
        self.assertEqual(journal['edited_at'],self.stamp+10)

    def test_vk_outage_does_not_apply_an_old_pending_post_to_new_excel(self):
        post=self.bulletin(teacher='Челноковой')
        waiting=self.run_import([post])
        corrected=[dict(self.base_row,teacher='Доц. А.Ю. Челнокова')]
        offline=self.run_import([],rows=corrected,failure='vk')
        self.assertEqual(offline['entries'],waiting['entries'])
        self.assertFalse(offline['vk_ok'])
        self.assertEqual(offline['vk_retry_queue'][0]['status'],'waiting_sources')
        self.assertEqual(json.loads((self.data/'base.json').read_text())['entries'],self.original)
        recovered=self.run_import([post],rows=corrected)
        self.assertEqual(recovered['vk_retry_queue'],[])
        self.assertEqual(recovered['entries'][0]['room'],'3407')

    def test_excel_outage_preserves_snapshot_and_new_post_waits_for_recovery(self):
        post=self.bulletin()
        offline=self.run_import([post],failure='excel')
        self.assertEqual(offline['entries'],self.original)
        self.assertFalse(offline['source_live'])
        waiting,=offline['vk_retry_queue']
        self.assertEqual((waiting['status'],waiting['post_id']),('waiting_sources',post['id']))
        self.assertIsNone(waiting['last_examined'])
        self.assertFalse((self.data/'posts.json').exists())
        recovered=self.run_import([post])
        self.assertEqual(recovered['entries'][0]['room'],'3407')
        self.assertEqual(recovered['vk_retry_queue'],[])

    def test_verified_deletion_clears_unapplied_pending_post_without_writing(self):
        post=self.bulletin(teacher='Челноковой')
        before=self.run_import([post])
        self.assertEqual(len(before['vk_retry_queue']),1)
        after=self.run_import([{'id':post['id'],'owner_id':-70091881,'is_deleted':True}])
        self.assertEqual(after['vk_retry_queue'],[])
        self.assertEqual(after['entries'],before['entries'])

    def test_no_attachment_is_added_to_pending_text_queue(self):
        photo={**self.bulletin(),'attachments':[{'type':'photo'}]}
        report=self.run_import([photo])
        self.assertEqual(report['vk_retry_queue'],[])
        self.assertEqual(report['entries'],self.original)

    def test_temporary_missing_post_waits_instead_of_disappearing(self):
        post=self.bulletin(teacher='Челноковой')
        before=self.run_import([post])
        after=self.run_import([])
        self.assertEqual(after['entries'],before['entries'])
        waiting,=after['vk_retry_queue']
        self.assertEqual(waiting['status'],'waiting_sources')
        self.assertEqual(waiting['last_examined'],before['vk_retry_queue'][0]['last_examined'])

    def test_outage_and_moving_wall_catch_up_beyond_the_first_page(self):
        target=self.bulletin(ident=200)
        newer=[dict(id=i,owner_id=-70091881,date=self.stamp+i,text='Новости факультета',
                    attachments=[]) for i in range(330,200,-1)]
        rows=[*newer,target]
        head_reads=0

        def broken_wall(method,params):
            nonlocal head_reads
            self.assertEqual(method,'wall.get')
            offset=params.get('offset',0)
            if not offset:
                head_reads+=1
                return dict(count=len(rows),items=rows[:100])
            return dict(count=len(rows),items=rows[offset+1:offset+101])

        with patch('scripts.vk_source.request',side_effect=broken_wall), patch('scripts.vk_source.time.sleep'):
            offline=self.run_import(real_vk=True)
        self.assertEqual(head_reads,3)
        self.assertEqual(offline['entries'],self.original)
        self.assertFalse(offline['vk_ok'])
        self.assertFalse((self.data/'posts.json').exists())

        moved=False
        offsets=[]
        def recovering_wall(method,params):
            nonlocal moved
            self.assertEqual(method,'wall.get')
            offset=params.get('offset',0)
            offsets.append(offset)
            if offset and not moved:
                moved=True
                rows.insert(0,dict(newer[0],id=331,date=self.stamp+331))
            return dict(count=len(rows),items=rows[offset:offset+100])

        with patch('scripts.vk_source.request',side_effect=recovering_wall), patch('scripts.vk_source.time.sleep'):
            recovered=self.run_import(real_vk=True)
            again=self.run_import(real_vk=True)
        self.assertEqual(offsets[:5],[0,90,0,90,0])  # restart at head, not at a stale offset
        self.assertTrue(recovered['vk_ok'])
        self.assertEqual(recovered['entries'][0]['room'],'3407')
        self.assertEqual([x['post_id'] for x in recovered['change_history']],[200])
        self.assertEqual([x['post_id'] for x in again['change_history']],[200])
        self.assertEqual(again['entries'],recovered['entries'])
