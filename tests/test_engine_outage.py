import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import engine

class EngineOutageTests(unittest.TestCase):
    def test_empty_baseline_does_not_overwrite_publication(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            data=root/'data'; docs=root/'docs'
            data.mkdir(); docs.mkdir()
            config=json.loads((engine.ROOT/'semester.json').read_text())
            (root/'semester.json').write_text(json.dumps(config))
            (data/'base.json').write_text(json.dumps({'group':engine.GROUP,'semester':config,'entries':[]}))
            original=json.dumps({'group':engine.GROUP,'entries':[]})
            (docs/'schedule.json').write_text(original)
            with patch.multiple(engine,ROOT=root,DATA=data,DOCS=docs), patch.object(engine,'fetch_mail_xlsx',side_effect=OSError('offline')), patch.object(engine,'fetch_vk_posts',side_effect=OSError('offline')), patch('scripts.import_plan.validate_entries',side_effect=lambda rows,periods:rows):
                with self.assertRaises(SystemExit):engine.run()
            self.assertEqual((docs/'schedule.json').read_text(),original)
            self.assertFalse((data/'posts.json').exists())

    def test_verified_baseline_survives_outage_and_recovers(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            data=root/'data'; docs=root/'docs'
            data.mkdir(); docs.mkdir()
            config=json.loads((engine.ROOT/'semester.json').read_text())
            (root/'semester.json').write_text(json.dumps(config))
            row=dict(group=engine.GROUP,id='outage-test',date=config['periods'][0][0],
                     time='15:40',end='17:00',subject='История',teacher='Иванов',kind='Лекция',room='3205')
            base=dict(group=engine.GROUP,semester=config,entries=[row])
            (data/'base.json').write_text(json.dumps(base))
            (docs/'schedule.json').write_text(json.dumps(dict(group=engine.GROUP,entries=[row],periods=config['periods'])))
            with patch.multiple(engine,ROOT=root,DATA=data,DOCS=docs):
                with patch.object(engine,'fetch_mail_xlsx',side_effect=OSError('offline')), patch.object(engine,'fetch_vk_posts',side_effect=OSError('offline')):
                    engine.run()
                offline=json.loads((docs/'schedule.json').read_text())
                self.assertEqual(offline['entries'],[row])
                self.assertFalse(offline['source_live'])
                self.assertFalse(offline['vk_ok'])
                self.assertEqual(json.loads((data/'base.json').read_text()),base)
                def fetch_validated(source, validate):
                    validate(b'fixture')
                    return b'fixture'
                with patch.object(engine, 'fetch_mail_xlsx', side_effect=fetch_validated), \
                     patch.object(engine, 'parse_xlsx', return_value=([row], [])) as parser, \
                     patch.object(engine, 'fetch_vk_posts', return_value=[]):
                    engine.run()
                parser.assert_called_once()
                recovered=json.loads((docs/'schedule.json').read_text())
                self.assertEqual(recovered['entries'],[row])
                self.assertTrue(recovered['source_live'])
                self.assertTrue(recovered['vk_ok'])
                self.assertEqual(recovered['errors'],[])

    def test_primary_layout_failure_still_shares_verified_workbook(self):
        from datetime import date, datetime
        config=json.loads((engine.ROOT/'semester.json').read_text())
        periods=[tuple(map(date.fromisoformat,p)) for p in config['periods']]
        workbook=[]
        def fetch(source,validate):
            validate(b'fixture')
            return b'fixture'
        with patch.object(engine,'fetch_mail_xlsx',side_effect=fetch), patch.object(engine,'parse_xlsx',side_effect=ValueError('broken primary layout')), patch('scripts.xlsx_groups.extract_group',return_value=([],None,'sheet')):
            result=engine.read_excel({},config,config['source'],periods,True,datetime.now(engine.TZ),workbook=workbook)
        self.assertFalse(result.live)
        self.assertIsNone(result.pending)
        self.assertEqual(workbook,[b'fixture'])

    def test_primary_history_failure_retains_valid_wall_transport(self):
        from datetime import date
        periods=[(date(2026,11,1),date(2026,12,30))]
        with patch.object(engine,'fetch_vk_posts',return_value=[]), patch.object(engine,'sync_history',side_effect=ValueError('bad primary history')):
            wall=engine.read_vk([],periods,[])
        self.assertFalse(wall.checked)
        self.assertTrue(wall.transport_checked)
