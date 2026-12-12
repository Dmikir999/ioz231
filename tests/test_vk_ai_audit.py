import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.vk_ai import CHECK, PROMPT, Reader, analyze, reserve_call, schema, validate
from scripts.vk_ai_audit import audit, score
from scripts.vk_language import parse_post
from scripts.vk_reconcile import reconcile
from tests.test_vk_production import bulletin, row

CASES = json.loads(
    Path(__file__).with_name("fixtures").joinpath("vk_dated_changes.json").read_text()
)
POSTS = {c["post"]["id"]: c["post"] for c in CASES}
POST = POSTS[19783]
OP = next(c["expected"] for c in CASES if c["post"] == POST)


class Fake:
    provider = "qwen"

    def __init__(self, *answers):
        self.answers = iter(answers)
        self.calls = []

    def __call__(self, prompt, facts):
        self.calls.append((prompt, facts))
        item = next(self.answers)
        if isinstance(item, Exception):
            raise item
        return item


class AuditTests(unittest.TestCase):
    def test_exact_positive_gate(self):
        result = score(CASES)
        self.assertEqual((result["posts"], result["expected"]), (35, 47))
        for key in ("precision", "recall", "exact_rate"):
            self.assertGreater(result[key], 0.95, result)
        self.assertEqual(result["missed_ids"], [])

    def test_duplicate_and_abstention_are_not_hits(self):
        with self.assertRaises(ValueError):
            score([CASES[0]] * 2)
        r = score(CASES, lambda p: {"operations": []})
        self.assertEqual(r["recall"], 0)
        self.assertIsNone(r["precision"])
        r = score([CASES[0]], lambda p: {"operations": 2 * CASES[0]["expected"]})
        self.assertEqual((r["precision"], r["exact_rate"]), (0.5, 0))

    def test_control_reverses_transfer_no_write_and_cache_invalidates(self):
        model = Fake(
            {"valid": True}, {"valid": False}, {"valid": True}, {"valid": True}
        )
        cache = {}
        post = copy.deepcopy(POST)
        self.assertTrue(audit([post], model, cache, 2)[0]["agreement"])
        self.assertEqual(
            model.calls[1][1]["operations"][0]["source_dates"],
            OP[0]["destination_dates"],
        )
        self.assertTrue(audit([post], model, cache, 0)[0]["agreement"])
        self.assertEqual(post, POST)
        edited = dict(post, edited=post["date"] + 10)
        self.assertFalse(audit([edited], model, cache, 2)[0]["agreement"])
        self.assertEqual(len(model.calls), 4)
        self.assertEqual(
            audit([dict(post, text=post["text"] + "!")], model, cache, 0)[0]["status"],
            "deferred",
        )

    def test_bad_evidence_or_outage(self):
        for key, value in [
            ("groups", ["ИОЗ-232"]),
            ("rooms", ["9999"]),
            ("teachers", ["Иванов"]),
            ("source_pairs", [True]),
            ("source_dates", ["2026-02-31"]),
        ]:
            with self.assertRaises(ValueError):
                validate({"operations": [dict(OP[0], **{key: value})]}, POST["text"])
        self.assertEqual(
            audit([POST], Fake(TimeoutError()), {}, 2)[0]["status"], "unavailable"
        )
        self.assertEqual(
            analyze(POST, Fake({"operations": [{}]}), {}, [2])["status"], "rejected"
        )
        self.assertEqual(audit([dict(POST, owner_id=0)], Fake(), {}, 2), [])

    def test_redact_and_require_second_read(self):
        m = Fake({"operations": OP}, {"valid": False})
        r = analyze(
            dict(
                POST,
                text=POST["text"] + " +7 (999) 123-45-67 a@b.ru https://example.com",
            ),
            m,
            {},
            [2],
        )
        self.assertEqual(r["status"], "review")
        self.assertEqual([x[0] for x in m.calls], [PROMPT, CHECK])
        for _, facts in m.calls:
            self.assertNotRegex(facts["text"], "999|@|https")

    def test_budget_is_persistent(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "quota"
            reserve_call(path, 5000, 3500)
            with self.assertRaises(OSError):
                reserve_call(path, 5000, 1501)
            reserve_call(path, 5000, 1500)

    @patch("scripts.vk_ai.request")
    def test_provider_contracts(self, send):
        send.return_value = {"message": {"content": '{"valid":true}'}}
        self.assertTrue(Reader("qwen")(CHECK, {})["valid"])
        self.assertEqual(send.call_args.args[1]["format"], schema(CHECK))
        send.side_effect = [
            {"access_token": "temporary", "expires_at": 9999999999999},
            {"choices": [{"message": {"content": '{"valid":false}'}}]},
        ]
        with (
            patch("scripts.vk_ai.reserve_call"),
            patch.dict(
                "os.environ",
                {
                    "GIGACHAT_CREDENTIALS": "test-only",
                    "GIGACHAT_MONTHLY_BUDGET": "8000",
                },
            ),
        ):
            self.assertFalse(Reader("giga")(CHECK, {})["valid"])
        self.assertTrue(send.call_args.args[0].startswith("https://api.giga.chat/"))

    @patch("scripts.vk_ai_audit.ocr")
    def test_media_review_and_unavailable(self, read):
        read.return_value = POST["text"]
        post = dict(POST, text="")
        m = Fake({"operations": OP}, {"valid": True})
        self.assertTrue(
            audit([post], m, {}, 2, {post["id"]: Path("x.png")})[0]["review"]
        )
        read.side_effect = TimeoutError()
        self.assertEqual(
            audit([post], m, {}, 2, {post["id"]: Path("x.png")})[0]["status"],
            "ocr_failed",
        )

    def test_assignment_mismatch_blocks_publication(self):
        for original, old, new in [
            (20052, "1п/г", "2п/г"),
            (19780, "ИОЗ-242", "ИОЗ-243"),
        ]:
            p = POSTS[original]
            parsed = parse_post(dict(p, text=p["text"].replace(old, new)))
            self.assertTrue(parsed["requires_review"])
            self.assertFalse(any(not o["flags"] for o in parsed["operations"]))

    def test_reverted_excel_blocks_stale_transfer(self):
        p = bulletin(
            "#ИОЗ_231 — занятие доц. Нидерман перенесено с VIII пары в пятницу 11.12 на VIII пару в пятницу 27.11."
        )
        before = [row("2026-12-11", "20:10", "source")]
        after = [row("2026-11-27", "20:10", "destination")]
        history = [(p["date"] + 1, after), (p["date"] + 2, before)]
        result, r = reconcile(before, p, excel_history=history)
        self.assertEqual(result, before)
        self.assertEqual(r["status"], "review")
        self.assertIn("исчезло", r["operations"][0]["reason"])
        self.assertEqual(
            reconcile(before, dict(p, edited=p["date"] + 3), excel_history=history)[1][
                "status"
            ],
            "applicable",
        )
