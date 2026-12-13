"""Small fixed comparison. Never imported by the publication path.

#20382, #20505 and #20514 come from saved group snapshots. #20517 and
#20523 use the masked RECENT transcript of Actions run 48965424117.
Only the day and masked text are sent. Labels are for local scoring only.
"""
import json
import logging
import time
from http.client import HTTPException
from collections import Counter
from datetime import datetime
from pathlib import Path

from scripts.domain import TZ
from scripts.vk_cloudru import CloudReader, MODEL
from scripts.vk_holdout import digest
from scripts.vk_hybrid import (
    CACHE, GUIDE, INVALID, PROMPT, evaluate, extract, prepare, relative_split, validate,
)
from scripts.vk_meter import Meter, QuotaExceeded, load_state
from scripts.vk_source import OWNER

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/vk_masked_comparison.json"
PROMPTS = {
    "literal": PROMPT + " Сначала выдели границы предложений и адресатов. "
              "Перепроверь направление каждого переноса, не меняй идентификаторы T.",
    "guided": PROMPT + GUIDE,
}


def cases():
    for item in json.loads(FIXTURE.read_text()):
        day = datetime.fromtimestamp(item["date"], TZ).date()
        facts = {"day": day.isoformat(), "text": item["text"]}
        post = dict(id=item["id"], text=item["text"], date=item["date"], owner_id=OWNER)
        if "archived_rules" in item:
            # Runs 48966026169 and 49072510257. No raw names exist in this transcript.
            base, arms, partial = item["archived_rules"], [], False
        else:
            # Freeze input even after the rolling semester archive changes.
            text = item["text"]
            for n, name in enumerate(("Иванова", "Петрова", "Сидорова"), 1):
                text = text.replace("T"+str(n), name)
            _, base, arms, partial, _ = prepare(dict(post, text=text))
        yield item["id"], (facts, base, arms, partial, relative_split(post, facts["text"])), item["expected"]


def counts(wanted, actual):
    def keyed(rows):
        return Counter(json.dumps(x) for x in rows)
    a, b = keyed(wanted), keyed(actual)
    return [sum((a & b).values()), sum((b - a).values()), sum((a - b).values())]


class Replay:
    """Pass the same two measured responses through the shadow decision logic."""
    def __init__(self, replies):
        self.replies = iter(replies)

    def complete(self, *args):
        rows = next(self.replies)
        if rows is None:
            raise ValueError("unavailable")
        return {"rows": rows}


def compare(reader, state):
    results = state.setdefault("comparison", {})
    started = time.monotonic()
    for pid, prepared, expected in cases():
        facts, base, *_ = prepared
        print("SCORE", pid, "rules", counts(expected, base))
        replies = []
        for variant, prompt in PROMPTS.items():
            key = digest([MODEL, prompt, facts])
            if key not in results:
                try:
                    result = extract(reader, prompt, facts, 640)
                except QuotaExceeded:
                    print("DEFER budget")
                    return
                except INVALID as exc:
                    print("INVALID", pid, variant, type(exc).__name__, reader.last)
                    result = None
                results[key] = result
                reader.meter.save()
            rows = results[key]
            if rows is not None:
                rows = validate(rows)
            replies.append(rows)
            print("SCORE", pid, variant, counts(expected, rows or []),
                  "valid", rows is not None)
        try:
            proposal = evaluate(prepared, Replay(replies))
        except INVALID:
            proposal = dict(hybrid=base, status="review")
        print("SCORE", pid, "hybrid", counts(expected, proposal["hybrid"]), proposal["status"])
        for method, rows in zip(("rules","literal","guided","hybrid"), [base,*replies,proposal["hybrid"]]):
            for group in ("ИОЗ-231", "ИОЗ-232", "ИЯЗ-231", "room", "scheduled", "transfer", "cancel"):
                def subset(records):
                    return [row for row in records if row[0] == group or group in row[7]]
                scores = counts(subset(expected), subset(rows or []))
                if any(scores):
                    print("SLICE", pid, method, group, scores)
            def scopes(records):
                return Counter(g for row in records for g in row[7])
            print("EXCESS_SCOPES", pid, method, sum((scopes(rows or [])-scopes(expected)).values()))
        print("ELAPSED", pid, round(time.monotonic()-started, 2))


def main():
    logging.basicConfig(level=logging.INFO)
    state = load_state(CACHE)
    if state is None:
        return 1
    reader = CloudReader(Meter("shadow", state, CACHE))
    try:
        compare(reader, state)
    except (OSError, HTTPException) as exc:
        print("Comparison stopped", type(exc).__name__, reader.last)
        return 1
    finally:
        print("SUMMARY requests", reader.calls, state.get("_usage", {}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
