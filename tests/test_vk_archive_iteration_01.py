"""Text evidence from eight original archive publications."""
import json
import unittest
from pathlib import Path
from scripts.vk_language import parse_post
from scripts.vk_production import apply_verified_changes

POSTS = {p["id"]: p for p in json.loads(
    (Path(__file__).parent / "fixtures" / "vk_archive_iteration_01.json").read_text(encoding="utf-8"))}

class ArchiveIterationTests(unittest.TestCase):
    def test_notice_not_a_concrete_change(self):
        for pid in (17987, 18102, 18195, 19274):
            with self.subTest(pid=pid):
                report = parse_post(POSTS[pid])
                self.assertFalse(report["unparsed"], report)
                self.assertEqual([o["type"] for o in report["operations"]], ["notice"])
                self.assertTrue(report["requires_review"])
                self.assertEqual(apply_verified_changes([], [POSTS[pid]])[2], [])

    def test_reference_not_a_change(self):
        for pid in (18776, 18916):
            with self.subTest(pid=pid):
                report = parse_post(POSTS[pid])
                self.assertFalse(report["unparsed"], report)
                self.assertEqual([o["type"] for o in report["operations"]], ["reference"])
                self.assertEqual(apply_verified_changes([], [POSTS[pid]])[2], [])

    def test_notice_does_not_consume_following_transfer(self):
        report = parse_post(POSTS[20509])
        self.assertFalse(report["unparsed"], report)
        self.assertEqual([o["type"] for o in report["operations"]], ["notice", "transfer"])
        self.assertEqual(report["operations"][1]["destination_pairs"], [2, 3])

    def test_secondary_lesson_does_not_reverse_transfer(self):
        report = parse_post(POSTS[20513])
        self.assertFalse(report["unparsed"], report)
        op, = report["operations"]
        self.assertEqual(op["type"], "transfer")
        self.assertEqual(op["source_date"], "2026-12-24")
        self.assertEqual(op["destination_date"], "2026-12-19")
        self.assertEqual(op["destination_pairs"], [2, 3])
        self.assertEqual(op["rooms"], ["3504"])
        self.assertTrue(report["requires_review"])
