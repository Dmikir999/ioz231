"""Regression cases for paid calls. No credentials or external services required."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.vk_cloudru import CloudReader, mask
from scripts.vk_hybrid import audit, evaluate, extract, prepare, select, validate
from scripts.vk_live import approvals
from scripts.vk_meter import Meter, QuotaExceeded, due, load_state, retry
from tests.test_vk_live import RELATIVE, LAST, Reader
from tests.test_vk_hybrid import POST, Fake, SLOTS


class GateTests(unittest.TestCase):
    def test_conflict_retry_is_delayed_and_cannot_override_dissent(self):
        cache = {}
        with patch("scripts.vk_meter.time.time", return_value=100):
            self.assertFalse(approvals([RELATIVE], cache, Reader([])))
            reader = Reader(LAST, LAST)
            self.assertFalse(approvals([RELATIVE], cache, reader))
            self.assertEqual(reader.calls, 0)
        with patch("scripts.vk_meter.time.time", return_value=21700):
            self.assertFalse(approvals([RELATIVE], cache, reader))
            self.assertEqual(reader.calls, 2)
            self.assertEqual(list(cache.values()), [{"reason":"manual"}])

    def test_backoff_terminates_and_transport_can_recover(self):
        with patch("scripts.vk_meter.time.time", return_value=0):
            first = retry(None, 'error')
            second = retry(first, 'error')
            third = retry(second, 'error')
        self.assertLess(first['after'], second['after'])
        self.assertFalse(due(third))
        cache = {}
        reader = Reader(LAST, OSError())
        reader.meter = Meter('live', cache)
        self.assertFalse(approvals([RELATIVE], cache, reader))
        key, = cache
        self.assertTrue(cache[key]['first_ok'])
        cache[key]['after'] = 0
        # The exact first response need not be paid for twice.
        self.assertEqual(approvals([RELATIVE], cache, Reader(LAST)), (key,))
        self.assertFalse(approvals([dict(RELATIVE, edited=10)], cache, allow_calls=False))

    def test_approval_excludes_other_groups(self):
        for group in ('ИОЗ_232', 'ИЯЗ_231'):
            post = dict(RELATIVE, text=RELATIVE['text'].replace('ИОЗ_231', group))
            reader = Reader()
            self.assertFalse(approvals([post], {}, reader))
            self.assertEqual(reader.calls, 0)
            self.assertTrue(select([post], supported_only=True)[0]['target'])

    def test_same_revision_once_and_no_live_duplication(self):
        self.assertFalse(select([RELATIVE], supported_only=True))
        self.assertFalse(select([POST], supported_only=True))
        p = dict(POST, text=POST['text'].replace('РЛ_252', 'ИОЗ_232'))
        self.assertEqual(len(select([p, p], supported_only=True)), 1)
        for key in ('is_deleted', 'is_pinned', 'attachments', 'copy_history'):
            self.assertFalse(prepare(dict(p, **{key:True})))

    def test_mask_and_abort_ambiguous_names(self):
        masked, _ = mask('доц. А.В. Иванова, Петров П.А. @student id123456 '
                         't.me/test +7 (999) 555-23-23 test@example.org', [])
        for word in ('Иванова','Петров','student','123456','t.me','999','example','А.В.', 'П.А.'):
            self.assertNotIn(word, masked)
        self.assertIsNone(mask('Мария Иванова', []))
        self.assertIsNone(mask('посторонний T1', []))


class AuditTests(unittest.TestCase):
    def test_empty_second_is_not_consent(self):
        base = [['transfer',['03-04'],['03-07','05-02'],[],[5,6],['T1'],[],['ИОЗ-231']]]
        out = evaluate(({},base,[],False,[]), Fake(base,[]))
        self.assertEqual(out['status'],'review')
        self.assertEqual(out['second'],[])

    def test_schema_dates_duplicates_aliases_and_scope(self):
        for slot, val in [(1,['02-31']), (4,[1,1]), (7,['ИОЗ-231','ИОЗ-231'])]:
            row = list(LAST[0])
            row[slot] = val
            with self.assertRaises(ValueError):
                validate([row])
        with self.assertRaises(ValueError):
            validate(LAST * 2)
        for text in ['T2 3405 ИОЗ-231', 'T1 3405 ИЯЗ-231','T1 3215 ИОЗ-231']:
            with self.assertRaises(ValueError):
                extract(Fake(LAST), '', {'text':text}, 640)

    def test_20523_isolated_failure_does_not_drop_success(self):
        # Archived description with a synthetic surname. The broken raw answer was not logged.
        p = dict(POST, id=20523, date=1796914146, text=(
            '❗#ИСТОБЩ_261 — занятие доц. Иванова во вторник 22.12 пройдёт на II паре, ауд. 3215.'))
        rows = select([p, POST])
        self.assertEqual(rows[0]['prepared'][1],
                         [['scheduled',[],['12-22'],[],[2],['T1'],['3215'],['ИСТОБЩ-261']]])
        cache, pending, saves = {}, {}, []
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = audit(rows, Fake([], ValueError("private"), [], SLOTS), cache,
                         pending=pending, save=lambda:saves.append(len(cache)))
        self.assertEqual(code,1)
        self.assertEqual(saves,[0,1])
        self.assertIn("INVALID 20523", output.getvalue())
        self.assertNotIn('private',output.getvalue())
        self.assertIn(rows[1]['key'],cache)
        pending[rows[0]['key']]['after'] = 0
        reader = Fake(rows[0]['prepared'][1])
        self.assertEqual(audit(rows, reader, cache, pending=pending),0)
        self.assertEqual(reader.calls,1)
        self.assertEqual(len(cache),2)
        self.assertFalse(pending)


class MeterTests(unittest.TestCase):
    def test_persistence_both_windows_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'state'
            meter = Meter('live',{},path)
            meter.reserve(b'call',30)
            meter.settle({'prompt_tokens':21,'completion_tokens':19})
            state = load_state(path)
            for period in ('day','month'):
                row = state['_usage'][period]
                self.assertEqual([row[k] for k in ('calls','input','output','unknown','reserved')],[1,21,19,0,0])
            for limits in [(1,10,500,500),(5,1,500,500),(5,10,310,500),(5,10,500,310)]:
                restored = Meter('live',state,path)
                restored.limits = limits
                with self.assertRaises(QuotaExceeded):
                    restored.reserve(b'call',30)
            path.write_text('{')
            self.assertIsNone(load_state(path))
            with self.assertRaises(QuotaExceeded):
                Meter('live',{'_usage':[]}).reserve(b'x',1)

    @patch.dict('os.environ', CLOUD_RU_API_KEY='test-only')
    @patch('scripts.vk_cloudru.HTTPSConnection')
    def test_usage_measured_even_when_model_schema_is_invalid(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(dict(
            usage=dict(prompt_tokens=40,completion_tokens=22),
            choices=[dict(finish_reason='stop',message=dict(content='{"rows":[],"rows":[]}'))]))
        state = {}
        reader = CloudReader(Meter('shadow',state))
        with self.assertRaises(ValueError):
            reader.complete('test',{},640)
        self.assertEqual(state['_usage']['day']['output'],22)
        response.status = 429
        with self.assertRaises(OSError):
            reader.complete('test',{},640)
        row = state['_usage']['day']
        self.assertEqual(row['unknown'],1)
        self.assertGreater(row['reserved'],640)

class ComparisonTests(unittest.TestCase):
    def test_blind_inputs_and_cached_responses(self):
        from scripts.vk_compare_prompts import cases, compare
        state = {}
        class Offline:
            calls = 0
            meter = Meter("shadow",state)
            def complete(self,prompt,facts,tokens):
                self.calls += 1
                if set(facts) != {"day","text"} or "expected" in prompt:
                    raise AssertionError("label leakage")
                return {"rows":[]}
        r = Offline()
        with contextlib.redirect_stdout(io.StringIO()):
            compare(r,state)
            compare(r,state)
        self.assertEqual(len(list(cases())),5)
        self.assertEqual(r.calls,10)
        self.assertNotIn("text",str(state))

    def test_newest_revision_and_deletion_take_precedence(self):
        fresh = dict(POST,edited=POST['date']+10)
        self.assertEqual(select([fresh,POST]),select([fresh]))
        self.assertFalse(select([dict(POST,is_deleted=True),fresh]))
        self.assertFalse(mask("API_key demo", []))

    def test_malformed_reply_does_not_confirm_transfer(self):
        for content in [None, {"rows":LAST,"other":1}, [], {"rows": [None]}]:
            class Invalid:
                calls = 0
                def complete(self, *args):
                    self.calls += 1
                    return content
            self.assertFalse(approvals([RELATIVE],{},Invalid()))

    def test_new_model_revision_invalidates_previous_agreement(self):
        cache = {}
        self.assertTrue(approvals([RELATIVE],cache,Reader(LAST,LAST)))
        for key in ("MODEL","REVISION"):
            with patch("scripts.vk_live."+key, "changed"):
                self.assertFalse(approvals([RELATIVE],cache,allow_calls=False))

    def test_invented_subgroup_is_rejected(self):
        item = list(LAST[0])
        item[7] = ["ИОЗ-231.7"]
        with self.assertRaises(ValueError):
            extract(Fake([item]), "", prepare(RELATIVE)[0], 640)

    def test_comparison_does_not_send_labels(self):
        from scripts.vk_compare_prompts import cases
        for pid, prepared, expected in cases():
            facts, base = prepared[:2]
            self.assertEqual(set(facts), {"text", "day"})
            self.assertNotRegex(facts['text'], 'Иванова|Сидорова|Петрова|@|https?://')
            self.assertEqual(extract(Fake(expected), "", facts, 640), expected)
            if pid == 20523:
                self.assertEqual(base,expected)

class ServiceRecoveryTests(unittest.TestCase):
    @patch.dict("os.environ", CLOUD_RU_API_KEY="test-only")
    @patch("scripts.vk_cloudru.HTTPSConnection")
    def test_persistent_rate_limit_does_not_spend_on_retry(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 429
        response.getheader.return_value = "1800"
        state = {}
        with patch("scripts.vk_meter.time.time",return_value=10):
            with self.assertRaises(OSError):
                CloudReader(Meter("shadow",state)).complete("test",{},10)
        self.assertEqual(state["_not_before"],1810)
        with patch("scripts.vk_meter.time.time",return_value=1809):
            with self.assertRaises(QuotaExceeded):
                CloudReader(Meter("shadow",state)).complete("test",{},10)
        self.assertEqual(conn.return_value.request.call_count,1)
        self.assertEqual(state["_usage"]["day"]["calls"],1)
        with patch("scripts.vk_meter.time.time",return_value=1810):
            Meter("shadow",state).reserve(b"ok",100)

    def test_diagnostics_contain_only_safe_field_codes(self):
        for index, value, code in [(1,"12-40","date_from_calendar"),(3,0,"pair_from"),
                                    (5,"private","teacher"),(6,"9999","unknown_room")]:
            row = list(LAST[0])
            row[index] = [value]
            service = Fake([row])
            with self.assertRaises(ValueError):
                extract(service,"",prepare(RELATIVE)[0],100)
            self.assertEqual(service.last,"schema_"+code)

    def test_multi_target_and_multiple_events_receive_guidance(self):
        from scripts.vk_hybrid import prompt_variant
        def variant(groups,base,text=""):
            return prompt_variant(dict(groups=groups,prepared=({"text":text},base,[],False,[])))
        self.assertEqual(variant(["ИОЗ-231"],LAST),"base")
        self.assertEqual(variant(["ИОЗ-231","ИОЗ-232"],LAST),"guided")
        self.assertEqual(variant(["ИЯЗ-231"],LAST+LAST),"guided")
        self.assertEqual(variant(["ИЯЗ-231"],LAST,"для подгруппы"),"guided")
