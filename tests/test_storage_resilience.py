import os
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path
from scripts.storage import read_json,write_json

class StorageResilienceTests(unittest.TestCase):
    def test_corrupt_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'snapshot.json'
            p.write_text('{')
            with self.assertRaises(ValueError):read_json(p,{},strict=True)
            self.assertEqual(read_json(p,{}),{})
            p.write_text('[]')
            with self.assertRaises(ValueError):read_json(p,{},strict=True)

    def test_missing_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(read_json(Path(d)/'missing.json',{},strict=True),{})

    def test_failed_write_preserves_previous(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'snapshot.json'
            write_json(p,{'ok':True})
            with self.assertRaises(ValueError):write_json(p,{'bad':float('nan')})
            self.assertEqual(read_json(p,{},strict=True),{'ok':True})
            self.assertEqual(list(Path(d).iterdir()),[p])

    def test_nonfinite_snapshot_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'snapshot.json'
            for value in ('NaN','Infinity','-Infinity'):
                p.write_text('{"value":'+value+'}')
                with self.assertRaises(ValueError):
                    read_json(p,{},strict=True)

    def test_snapshot_batch_preflight(self):
        from scripts.storage import write_snapshots
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'base.json',Path(d)/'schedule.json'
            write_json(a,{'old':1})
            write_json(b,{'old':2})
            with self.assertRaises(ValueError):
                write_snapshots([(a,{'new':1}),(b,{'bad':float('nan')})])
            self.assertEqual(read_json(a,{}),{'old':1})
            self.assertEqual(read_json(b,{}),{'old':2})
            self.assertEqual(set(Path(d).iterdir()),{a,b})
            write_snapshots([(a,{'new':1}),(b,{'new':2})])
            self.assertEqual(read_json(a,{}),{'new':1})
            self.assertEqual(read_json(b,{}),{'new':2})

    def test_failed_second_replace_can_be_retried(self):
        from scripts.storage import write_snapshots
        with tempfile.TemporaryDirectory() as directory:
            first, second = (Path(directory) / name for name in ('base.json', 'schedule.json'))
            snapshots = [(first, {'revision': 2}), (second, {'revision': 2})]
            write_snapshots([(path, {'revision': 1}) for path, _ in snapshots])
            replace = os.replace

            def interrupt(source, target):
                if target == second:
                    raise OSError('interrupted')
                replace(source, target)

            with patch('scripts.storage.os.replace', side_effect=interrupt), self.assertRaises(OSError):
                write_snapshots(snapshots)
            self.assertEqual([read_json(path, {})['revision'] for path, _ in snapshots], [2, 1])
            self.assertEqual(set(first.parent.iterdir()), {first, second})
            write_snapshots(snapshots)
            self.assertEqual([read_json(path, {})['revision'] for path, _ in snapshots], [2, 2])
