"""Prospective VK evaluation. No source text or inferred labels in the manifest."""
import hashlib
import json
import os
from pathlib import Path

from scripts.vk_source import OWNER

LAST_SEEN = 20526
ARCHIVE = Path(".hybrid-audit/holdout.json")
REPORT = Path("holdout-report")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def manifest(feed, selected):
    keys = {p["id"]: p["key"] for p in selected}
    rows = []
    for p in feed:
        if p["id"] <= LAST_SEEN or p.get("owner_id") != OWNER or p.get("is_deleted"):
            continue
        text = p["text"]
        rows.append(dict(id=p["id"], published=p["date"], edited=p.get("edited") or 0,
                         url=f"https://vk.com/wall{OWNER}_{p['id']}",
                         content=digest([text, p.get("attachments") or [], p.get("copy_history") or []]),
                         normalized=digest(" ".join(text.casefold().split())) if text.strip() else None,
                         key=keys.get(p["id"])))
    return rows


def collect(history, rows, cache, sha):
    seen = {r["id"] for r in history.values()}
    texts = {r["normalized"] for r in history.values() if r["normalized"]}
    for row in sorted(rows, key=lambda x: x["id"]):
        rev = digest([row["id"], row["edited"], row["content"]])
        if rev not in history:
            reason = ("revision" if row["id"] in seen or row["edited"] else
                      "duplicate" if row["normalized"] in texts else "new")
            history[rev] = dict(row, cohort=reason, prediction=None, first_seen_sha=sha)
            seen.add(row["id"])
            if row["normalized"]:
                texts.add(row["normalized"])
        entry = history[rev]
        if entry["prediction"] is None and row["key"] and row["key"] in cache:
            entry.update(prediction=cache[row["key"]], model_sha=sha, key=row["key"])
    return history


def export(rows, cache):
    history = json.loads(ARCHIVE.read_text()) if ARCHIVE.exists() else {}
    collect(history, rows, cache, os.getenv("GITHUB_SHA", "local"))
    REPORT.mkdir(exist_ok=True)
    ARCHIVE.parent.mkdir(exist_ok=True)
    ARCHIVE.write_text(json.dumps(history, ensure_ascii=False))
    blind, predictions = [], {}
    for rev, entry in history.items():
        blind.append(dict(revision=rev, **{k: entry[k] for k in
                          ("id", "url", "published", "edited", "content", "cohort")}))
        predictions[rev] = {k: entry.get(k) for k in ("key", "prediction", "model_sha", "first_seen_sha")}
    for name, data in [("sources", blind), ("predictions", predictions)]:
        (REPORT / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False, indent=2))
    pool = [e for e in history.values() if e["cohort"] == "new"]
    count = sum(e["prediction"] is not None for e in pool)
    return (f"После №{LAST_SEEN} в архиве {len(pool)} новых записей без повторов и правок. "
            f"Сохранено прогнозов {count}. Остальные требуют проверки пропуска. "
            "Разметка проводится отдельно.\n")
