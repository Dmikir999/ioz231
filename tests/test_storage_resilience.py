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
