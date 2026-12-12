import json
import unittest
from unittest.mock import patch

from scripts.vk_ai import CHECK
from scripts.vk_cloudru import CloudReader, HOST, MODEL, prepare, run

POST = {"id": 20505, "date": 1796653975, "owner_id": -70091881,
        "text": "📌 #ИОЗ_231 — во вторник 08.12 занятия доц. Козловой пройдут в ауд. 3307."}


@patch.dict("os.environ", {"CLOUD_RU_API_KEY": "test-key"})
class CloudAudit(unittest.TestCase):
    @patch("scripts.vk_cloudru.HTTPSConnection")
    def test_strict_verification_and_cache(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.side_effect = [
            json.dumps({"choices": [{"finish_reason": "stop",
                                     "message": {"content": json.dumps({"valid": verdict})}}]})
            for verdict in [True, False, True, True]
        ]
        reader = CloudReader()
        cache = {}
        self.assertEqual(run([POST], reader, cache), 0)
        self.assertEqual(list(cache.values()), ["checked"])
        self.assertEqual(run([POST], reader, cache), 0)
        self.assertEqual(reader.calls, 2)
        conn.assert_called_with(HOST, timeout=60)
        method, path, body, headers = conn.return_value.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer test-key")
        self.assertEqual(json.loads(body)["model"], MODEL)
        self.assertNotIn("Козловой", body.decode())
        self.assertNotIn("test-key", body.decode())
        self.assertIn("9999", body.decode())
        self.assertEqual(run([dict(POST, edited=POST["date"] + 1)], reader, cache), 0)
        self.assertEqual(list(cache.values()), ["checked", "review"])

    @patch("scripts.vk_cloudru.HTTPSConnection")
    def test_fail_closed_and_never_redirect(self, conn):
        for status in (301, 401, 403, 429, 500):
            response = conn.return_value.getresponse.return_value
            response.status = status
            reader = CloudReader()
            cache = {}
            self.assertEqual(run([POST, POST], reader, cache), 1)
            self.assertEqual(reader.calls, 1)
            self.assertEqual(cache, {})
            response.read.assert_not_called()

    @patch("scripts.vk_cloudru.HTTPSConnection")
    def test_non_boolean_rejected(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"choices": [
            {"finish_reason": "stop", "message": {"content": '{"valid":"true"}'}}
        ]})
        with self.assertRaises(ValueError):
            CloudReader()(CHECK, {})

    def test_skip_external_or_removed_posts(self):
        for change in ({"attachments":[{}]}, {"copy_history":[{}]}, {"state":"unavailable"}):
            self.assertIsNone(prepare(dict(POST, **change)))

    def test_missing_secret(self):
        with patch.dict("os.environ", {"CLOUD_RU_API_KEY": ""}), self.assertRaises(SystemExit):
            CloudReader()
