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
            with patch.multiple(engine,ROOT=root,DATA=data,DOCS=docs), patch.object(engine,'fetch_mail_xlsx',side_effect=OSError('offline')), patch.object(engine,'fetch_vk_posts',side_effect=OSError('offline')), patch.object(engine,'validate_entries',side_effect=lambda rows,periods:rows):
                with self.assertRaises(SystemExit):engine.run()
            self.assertEqual((docs/'schedule.json').read_text(),original)
            self.assertFalse((data/'posts.json').exists())
