import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import vk_holdout as h


def post(pid, text="объявление", **kw):
    return dict(id=pid, text=text, date=1797002926, owner_id=h.OWNER, **kw)


class HoldoutTests(unittest.TestCase):
    def test_controls_duplicates_and_updates(self):
        rows = h.manifest([post(20505), post(20526), post(20528, " ОБЪЯВЛЕНИЕ "),
                           post(20527), post(20529, "правка", edited=3),
                           post(20530, is_deleted=True)], [])
        archive = h.collect({}, rows, {}, "a")
        h.collect(archive, rows, {}, "b")
        h.collect(archive, h.manifest([post(20527, "ещё")], []), {}, "b")
        self.assertEqual([x["cohort"] for x in archive.values()],
                         ["new", "duplicate", "revision", "revision"])

    def test_first_success_is_frozen(self):
        row = h.manifest([post(20527)], [dict(id=20527, key="a")])
        history = h.collect({}, row, {}, "1")
        self.assertIsNone(next(iter(history.values()))["prediction"])
        h.collect(history, row, {"a": {"hybrid": []}}, "2")
        h.collect(history, row, {"a": {"hybrid": ["wrong"]}}, "3")
        record, = history.values()
        self.assertEqual(record["prediction"], {"hybrid": []})
        self.assertEqual(record["model_sha"], "2")

    def test_no_answer_leakage_and_unparsed_counted(self):
        rows = h.manifest([post(20527), post(20528, "вложение", attachments=[{}])],
                          [dict(id=20527, key="a")])
        with tempfile.TemporaryDirectory() as d, patch.object(h, 'ARCHIVE', Path(d)/'cache'), \
                patch.object(h, 'REPORT', Path(d)/'report'):
            h.export(rows, {"a": {"hybrid": ["answer"]}})
            h.export([], {})
            blind = (h.REPORT/'sources.json').read_text()
            self.assertEqual(len(json.loads(blind)), 2)
            for word in ("answer", "объявление", "вложение", "prediction", "hybrid", "key"):
                self.assertNotIn(word, blind)
            self.assertIn("answer", (h.REPORT/'predictions.json').read_text())
