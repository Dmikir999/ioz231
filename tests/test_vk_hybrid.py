"""Offline checks for the shadow workflow. Never access VK or Cloud.ru."""
import copy
import unittest

from scripts.vk_hybrid import (
    OWNER, audit, evaluate, prepare, propose, relative_split, select, summary, validate,
)

SPLIT = ("❗#РЛ_252 — в субботу 19.12 пройдут занятия доц. Иванова вместо прошедшей среды. "
         "На I-II парах занятия для 5-й подгруппы и на III-IV парах занятия для 4-й подгруппы. Ауд. 3405.")
POST = dict(id=20517, date=1796900197, owner_id=OWNER, text=SPLIT)
SLOTS = [["transfer", ["12-09"], ["12-19"], [], [1,2], ["T1"], ["3405"], ["РЛ-252.5"]],
         ["transfer", ["12-09"], ["12-19"], [], [3,4], ["T1"], ["3405"], ["РЛ-252.4"]]]


class Fake:
    def __init__(self, *answers):
        self.calls = 0
        self.last = "network"
        self.answers = iter(answers)

    def complete(self, prompt, facts, tokens):
        self.calls += 1
        result = next(self.answers)
        if isinstance(result, Exception):
            raise result
        return {"rows": copy.deepcopy(result)}


class ShadowTests(unittest.TestCase):
    def test_scoped_relative_date_needs_model_confirmation(self):
        prepared = prepare(POST)
        self.assertNotIn("Иванова", str(prepared))
        self.assertEqual(prepared[-1], SLOTS)
        result = evaluate(prepared, Fake([], SLOTS))
        self.assertEqual(result["hybrid"], SLOTS)
        self.assertEqual(result["status"], "suggestion_review")
        self.assertEqual(evaluate(prepared, Fake([], SLOTS[:1]))["hybrid"], prepared[1])

    def test_ambiguous_revision_or_conflicting_slots(self):
        masked = prepare(POST)[0]["text"]
        self.assertEqual(relative_split(dict(POST, edited=POST["date"]+86400), masked), [])
        for text in [masked.replace("субботу","пятницу"), masked.replace("4-й","5-й"),
                     masked.replace("I-II","III-II"), masked+" Кроме лекций."]:
            self.assertEqual(relative_split(POST, text), [])

    def test_literal_multi_date_assignment(self):
        op = ["transfer", ["12-16"], ["11-17","12-15"], [], [1,2], ["T1"], ["3421"], ["ИОЗ-241.1"]]
        arms = [{"date":"2026-11-17","pairs":[1]}, {"date":"2026-12-15","pairs":[2]}]
        model = [[op[0],op[1],[d],[],[i],*op[5:]] for i,d in enumerate(op[2],1)]
        self.assertEqual(propose([op],model,arms),model)
        self.assertEqual(propose([op],model,arms[::-1]),[op])
        self.assertEqual(propose([op],model[:1],arms),[op])
        self.assertEqual(propose([op],model,[]),[op])

    def test_empty_retry_cannot_erase_surviving_slot(self):
        op = ["restriction", [], ["12-17"], [], [3], ["T1"], [], ["ИСТ-251"]]
        model = [["scheduled", *op[1:]]]
        prepared = ({}, [op], [], False, [])
        result = evaluate(prepared, Fake(model, []))
        self.assertEqual(result["hybrid"], model)
        self.assertEqual(result["status"], "suggestion_review")
        self.assertEqual(op[0], "restriction")
        other = copy.deepcopy(model)
        other[0][7] = ["ИОЗ-231"]
        self.assertEqual(evaluate(prepared, Fake(other, []))["hybrid"], [op])

    def test_cache_and_privacy(self):
        rows = select([POST])
        self.assertFalse(rows[0]["target"])
        cache = {}
        reader = Fake([], SLOTS)
        self.assertEqual(audit(rows,reader,cache),0)
        self.assertEqual(audit(rows,reader,cache,0),0)
        self.assertEqual(reader.calls,2)
        self.assertNotIn("Иванова",summary(rows,cache))
        self.assertNotIn("Иванова",str(cache))
        self.assertNotEqual(rows[0]["key"],select([dict(POST,edited=POST["date"]+1)])[0]["key"])
        self.assertNotEqual(rows[0]["key"],select([dict(POST,text=SPLIT.replace("3405","3406"))])[0]["key"])

    def test_invalid_fallback_and_failure(self):
        rows = select([POST])
        for failure in (OSError(), ValueError()):
            cache = {}
            self.assertEqual(audit(rows,Fake(failure,failure),cache),1)
            self.assertFalse(cache)
        self.assertEqual(audit(rows, Fake(), {}, 1),0)
        for index, value in [(3,[True]),(4,[12]),(5,["Иванов"]),(7,[])]:
            data = copy.deepcopy(SLOTS)
            data[0][index]=value
            with self.assertRaises(ValueError):
                validate(data)

    def test_external_content_is_excluded(self):
        for change in (dict(owner_id=2),dict(is_deleted=True),dict(attachments=[{}]),dict(copy_history=[{}])):
            self.assertFalse(select([dict(POST,**change)]))
