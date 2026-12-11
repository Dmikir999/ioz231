import json,unittest
from pathlib import Path
from scripts.qwen_snapshot_guard import screen
from scripts.qwen_diagnostics import project_expected
class SnapshotGuardTests(unittest.TestCase):
    def test_real_preannouncement_rows(self):
        cases=json.loads(Path('tests/qwen_relation_development.json').read_text())['cases']
        c=next(x for x in cases if x['post']['id']==20505)
        snap=json.loads(Path('tests/fixtures/qwen_context_20261127.json').read_text())
        r=screen(c['post'],{'операции':project_expected(c['expected'])},[snap])
        self.assertEqual(r['operations'][0]['status'],'source_exists',r)
        self.assertEqual(set(r['operations'][0]['source_row_ids']),{'c7aa5e464b2fda','5183e6bc7b12ce'})
        self.assertFalse(r['accepted_for_application'])
        r=screen(c['post'],{'операции':project_expected(c['expected'])},[dict(snap,imported_at='2026-12-31T12:00:00+03:00')])
        self.assertEqual(r['operations'][0]['status'],'review')
