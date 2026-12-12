"""Offline and scheduled VK audits, isolated from the schedule publisher."""

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path

from scripts.group_context import DEFAULT_CONTEXT
from scripts.vk_ai import Reader, analyze, canonical, verify_rules
from scripts.vk_language import parse_post


def score(cases, predict=parse_post):
    actual = expected = hits = exact = 0
    misses = []
    ids = set()
    for case in cases:
        post = case["post"]
        if post["id"] in ids or not case["expected"]:
            raise ValueError("Duplicate or empty positive label")
        ids.add(post["id"])
        report = predict(post)
        truth = Counter(map(canonical, case["expected"]))
        got = Counter(map(canonical, report["operations"]))
        hits += (truth & got).total()
        actual += got.total()
        expected += truth.total()
        if got == truth and not report.get("unparsed"):
            exact += 1
        else:
            misses.append(post["id"])
    return {
        "posts": len(ids),
        "exact": exact,
        "missed_ids": misses,
        "matches": hits,
        "expected": expected,
        "predicted": actual,
        "precision": hits / actual if actual else None,
        "recall": hits / expected if expected else None,
        "exact_rate": exact / len(ids) if ids else None,
    }


def ocr(path):
    if (
        path.suffix.lower() not in {".png", ".jpg", ".jpeg"}
        or path.stat().st_size > 8_000_000
    ):
        raise ValueError("Expected a local PNG/JPEG under 8 MB")
    return subprocess.run(
        ["tesseract", str(path.resolve()), "stdout", "-l", "rus+eng"],
        timeout=25,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def audit(posts, reader, cache, max_calls, images=None):
    rows = []
    budget = [max_calls]
    for post in sorted(posts, key=lambda p: p["date"], reverse=True):
        if post.get("owner_id") != -70091881:
            continue
        image = (images or {}).get(post["id"])
        if image:
            try:
                post = dict(post, text=post["text"] + "\n" + ocr(image))
            except (OSError, ValueError, subprocess.SubprocessError):
                rows.append({"id": post["id"], "status": "ocr_failed"})
                continue
        if not DEFAULT_CONTEXT.mentions(post["text"]):
            continue
        rule = parse_post(post)
        if reader.provider == "qwen" and not rule["unparsed"] and not image:
            result = verify_rules(post, rule["operations"], reader, cache, budget)
        else:
            result = analyze(post, reader, cache, budget)
        agreement = (
            result["status"] == "checked"
            and not rule["unparsed"]
            and Counter(map(canonical, result["operations"]))
            == Counter(map(canonical, rule["operations"]))
        )
        rows.append(
            {
                "id": post["id"],
                "status": result["status"],
                "agreement": agreement,
                "review": bool(
                    image
                    or post.get("attachments")
                    or post.get("copy_history")
                    or rule["requires_review"]
                    or not agreement
                ),
            }
        )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", action="store_true")
    parser.add_argument("--provider", choices=["qwen", "giga"], default="qwen")
    parser.add_argument("--cache", type=Path, default=Path(".vk-ai/cache.json"))
    parser.add_argument("--calls", type=int, default=8, choices=range(21))
    parser.add_argument(
        "--image",
        type=Path,
        action="append",
        default=[],
        help="Local image named POST_ID.png",
    )
    parser.add_argument("--posts", type=Path, default=Path("data/posts.json"))
    args = parser.parse_args()
    if args.benchmark:
        cases = json.loads(Path("tests/fixtures/vk_dated_changes.json").read_text())
        print(json.dumps(score(cases)))
        return
    if args.provider == "giga" and args.image:
        parser.error("OCR is local only")
    cache = json.loads(args.cache.read_text()) if args.cache.exists() else {}
    posts = json.loads(args.posts.read_text())["items"]
    rows = audit(
        posts,
        Reader(args.provider),
        cache,
        args.calls,
        {int(p.stem): p for p in args.image},
    )
    args.cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(list(cache.items())[-512:]), ensure_ascii=False))
    tmp.replace(args.cache)
    print(json.dumps(rows, ensure_ascii=False))


if __name__ == "__main__":
    main()
